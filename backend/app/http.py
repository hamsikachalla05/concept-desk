"""A small resilient HTTP layer: timeouts, bounded retries with backoff, typed errors.

Every failure becomes an `UpstreamError` whose `safe_message` names what went wrong
(timeout, DNS, TLS certificate, HTTP status, rate limit...) without any secret in it,
and every failure is logged with provider, host, path, HTTP status and attempt number.
"""

from __future__ import annotations

import asyncio
import logging
import random
import re
import ssl
import sys
import traceback
from typing import Any

import certifi
import httpx

from .config import get_settings

log = logging.getLogger("concept_desk.http")

RETRY_STATUS = {429, 500, 502, 503, 504}
USER_AGENT = "ConceptDesk/1.0 (idea research assistant)"

# Failure kinds. "connect", "timeout" and "dns" are about reaching the host at all; the
# pipeline uses them to stop hammering a source that cannot be reached from this machine.
CONNECTIVITY_KINDS = {"timeout", "connect", "dns", "tls"}

_SECRET_PATTERNS = [
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-~+/=]{6,}"),
    re.compile(r"(?i)((?:api[_-]?key|apikey|token|access_token|key|mailto)=)[^&\s\"']+"),
    re.compile(r"(?i)(\"?(?:api[_-]?key|x-api-key|authorization|token)\"?\s*[:=]\s*\"?)[^\"',\s}]{6,}"),
    re.compile(r"\b(tvly-)[A-Za-z0-9_\-]{6,}"),
    re.compile(r"\b(gh[pousr]_)[A-Za-z0-9]{10,}"),
    re.compile(r"\b(github_pat_)[A-Za-z0-9_]{10,}"),
    re.compile(r"\b(gsk_)[A-Za-z0-9]{10,}"),
    re.compile(r"\b(sk-or-)[A-Za-z0-9\-]{10,}"),
    re.compile(r"\b(AIza)[A-Za-z0-9_\-]{10,}"),
]


def _configured_secrets() -> list[str]:
    s = get_settings()
    vals = [s.tavily_api_key, s.github_token, s.semantic_scholar_api_key, s.openalex_api_key, s.gemini_api_key, s.groq_api_key,
            s.openrouter_api_key, s.openalex_mailto]
    return [v.strip() for v in vals if v and len(v.strip()) >= 6]


def sanitize(text: str | None, limit: int = 300) -> str:
    """Remove API keys, tokens and e-mail addresses from text meant for logs or users."""
    if not text:
        return ""
    out = str(text)
    for secret in _configured_secrets():
        out = out.replace(secret, "[redacted]")
    for pat in _SECRET_PATTERNS:
        out = pat.sub(lambda m: m.group(1) + "[redacted]", out)
    out = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "[email]", out)
    out = " ".join(out.split())
    return out[:limit] + ("…" if len(out) > limit else "")


def log_safely(logger: logging.Logger, message: str, exc: BaseException) -> None:
    """Log an unexpected error without its message, which can quote the idea or a model's answer."""
    frames = traceback.extract_tb(exc.__traceback__)[-4:]
    where = " <- ".join(f"{f.filename.replace(chr(92), '/').rsplit('/', 1)[-1]}:{f.lineno} {f.name}" for f in reversed(frames))
    cause = exc.__cause__ or exc
    logger.error("%s: %s at %s cause=%s errno=%s", message, type(exc).__name__, where,
                 type(cause).__name__, getattr(cause, "errno", None))


def _where(url: str | httpx.URL) -> str:
    """host + path only: query strings can carry keys."""
    u = httpx.URL(str(url))
    return f"{u.host}{u.path}"


class UpstreamError(Exception):
    """An external source failed. The message is safe to show to users (no secrets)."""

    def __init__(self, provider: str, message: str, status: int | None = None, kind: str | None = None):
        message = sanitize(message, 400)
        super().__init__(f"{provider}: {message}")
        self.provider = provider
        self.status = status
        self.kind = kind or ("http" if status else "other")
        self.safe_message = message

    @property
    def is_connectivity(self) -> bool:
        return self.kind in CONNECTIVITY_KINDS


class SecureClientError(RuntimeError):
    """Shared local setup failure. Changing upstream providers cannot repair it."""


def ssl_context() -> ssl.SSLContext:
    """Trust the operating system's certificate store as well as certifi's bundle.

    Certificate checks stay fully on. Using the OS store means the app trusts what the
    machine's browsers and curl trust: on Windows that includes the root that antivirus
    HTTPS scanning (for example Avast Web Shield) installs, which certifi does not know.
    """
    # Mirror Python's verified client defaults without its SSLKEYLOGFILE hook.
    # Clearing the variable, even briefly, would affect concurrent requests.
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.verify_mode = ssl.CERT_REQUIRED
    ctx.check_hostname = True
    if sys.version_info >= (3, 13):
        ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN | ssl.VERIFY_X509_STRICT
    ctx.load_verify_locations(cafile=certifi.where())
    if get_settings().http_trust_os_store:
        try:
            ctx.load_default_certs(ssl.Purpose.SERVER_AUTH)
        except Exception:  # noqa: BLE001 - fall back to certifi only
            log.warning("could not load the operating system certificate store; using certifi only")
    return ctx


SCHOLAR_BLOCKED = "Semantic Scholar access is disabled for this request"


def scholar_blocked(url: str) -> bool:
    """True for any semanticscholar.org address while Semantic Scholar is off (no anonymous requests at all)."""
    host = (httpx.URL(url).host or "").lower().rstrip(".")
    return (host == "semanticscholar.org" or host.endswith(".semanticscholar.org")) and not get_settings().scholar_key()


async def _scholar_policy(request: httpx.Request) -> None:
    # Also cover redirects and links found by unrelated web searches.
    host = request.url.host.lower().rstrip(".")
    if host == "semanticscholar.org" or host.endswith(".semanticscholar.org"):
        key = get_settings().scholar_key()
        if not key or (host == "api.semanticscholar.org" and request.headers.get("x-api-key") != key):
            raise httpx.UnsupportedProtocol(SCHOLAR_BLOCKED, request=request)


def make_client(timeout: float | None = None) -> httpx.AsyncClient:
    s = get_settings()
    read = timeout or s.http_timeout_seconds
    try:
        return httpx.AsyncClient(
            timeout=httpx.Timeout(read, connect=min(s.http_connect_timeout_seconds, read)),
            headers={"User-Agent": USER_AGENT},
            follow_redirects=True,
            event_hooks={"request": [_scholar_policy]},
            verify=ssl_context(),
        )
    except (OSError, ValueError, RuntimeError, ImportError) as exc:
        raise SecureClientError("Secure HTTP client initialisation failed") from exc


def classify_transport_error(exc: Exception) -> tuple[str, str]:
    """(kind, human message) for a network-level failure."""
    text = str(exc)
    chain = f"{text} {exc.__cause__!s} {exc.__context__!s}".lower()
    if isinstance(exc, httpx.ConnectTimeout):
        return "timeout", "connection timed out (the host could not be reached from this network)"
    if isinstance(exc, httpx.TimeoutException):
        return "timeout", f"request timed out ({type(exc).__name__})"
    if "certificate" in chain or "ssl" in chain:
        return "tls", f"TLS certificate verification failed ({sanitize(text, 160)})"
    if "getaddrinfo" in chain or "name or service not known" in chain or "nodename nor servname" in chain or "11001" in chain:
        return "dns", "DNS lookup failed for the host"
    if isinstance(exc, (httpx.ConnectError, httpx.NetworkError)):
        return "connect", f"could not connect ({type(exc).__name__}: {sanitize(text, 160) or 'no detail'})"
    return "connect", f"transport error ({type(exc).__name__}: {sanitize(text, 160) or 'no detail'})"


def _body_excerpt(resp: httpx.Response) -> str:
    try:
        data = resp.json()
        if isinstance(data, dict):
            for k in ("message", "error", "detail", "errors"):
                if data.get(k):
                    return sanitize(str(data[k]), 160)
    except ValueError:
        pass
    return sanitize(resp.text, 160)


async def request_json(
    client: httpx.AsyncClient,
    provider: str,
    method: str,
    url: str,
    *,
    retries: int | None = None,
    **kwargs: Any,
) -> Any:
    """Perform a request and return parsed JSON, retrying transient failures.

    Retried: timeouts, connection errors, HTTP 429 and 5xx (honouring Retry-After, capped).
    Not retried: TLS certificate failures, DNS failures, other 4xx.
    """
    s = get_settings()
    max_retries = s.http_max_retries if retries is None else retries
    where = _where(url)
    attempt = 0
    while True:
        try:
            resp = await client.request(method, url, **kwargs)
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            kind, msg = classify_transport_error(exc)
            retryable = kind in ("timeout", "connect")
            log.warning("upstream %s %s %s failed attempt=%d/%d kind=%s", provider, method, where,
                        attempt + 1, max_retries + 1, kind)
            if retryable and attempt < max_retries:
                await _backoff(attempt)
                attempt += 1
                continue
            raise UpstreamError(provider, msg, kind=kind) from exc

        code = resp.status_code
        if code in RETRY_STATUS and attempt < max_retries:
            delay = await _backoff(attempt, resp.headers.get("retry-after"), cap=s.http_max_backoff_seconds)
            log.warning("upstream %s %s %s HTTP %d attempt=%d/%d retrying in %.1fs", provider, method, where, code,
                        attempt + 1, max_retries + 1, delay)
            attempt += 1
            continue
        if code >= 400:
            detail = _body_excerpt(resp)
            log.warning("upstream %s %s %s HTTP %d (final)", provider, method, where, code)  # the body can echo the query
            if code in (401, 403):
                raise UpstreamError(provider, f"access denied (HTTP {code}): {detail or 'no detail'}; check the API key, "
                                              "its permissions or the account's quota", code, kind="auth")
            if code == 429:
                raise UpstreamError(provider, f"rate limited (HTTP 429) after {attempt + 1} attempts", 429, kind="rate_limit")
            raise UpstreamError(provider, f"HTTP {code}" + (f": {detail}" if detail else ""), code, kind="http")
        try:
            return resp.json()
        except ValueError as exc:
            log.warning("upstream %s %s %s HTTP %d returned non-JSON", provider, method, where, code)
            raise UpstreamError(provider, f"returned a response that was not JSON (HTTP {code})", code, kind="bad_response") from exc


async def _backoff(attempt: int, retry_after: str | None = None, cap: float = 8.0) -> float:
    delay = 0.5 * (2**attempt) + random.uniform(0, 0.25)
    if retry_after:
        try:
            delay = max(delay, float(retry_after))
        except ValueError:
            pass
    delay = min(delay, cap)
    await asyncio.sleep(delay)
    return delay
