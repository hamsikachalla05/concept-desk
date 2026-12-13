"""Check that each research source can be reached from this machine.

Run from the backend folder:  python -m scripts.diagnose_sources

For each provider it makes one small real request with the same HTTP settings the app
uses, and prints the HTTP status, time taken and exception type. It never prints API
keys: it only says whether each key is set and how long it is.
"""

from __future__ import annotations

import asyncio
import os
import socket
import sys
import time

import httpx

from app.config import get_settings
from app.research.adapters.semantic_scholar import SemanticScholarAdapter
from app.http import USER_AGENT, sanitize, ssl_context

PROXY_VARS = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "all_proxy", "no_proxy",
              "SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE")


def key_state(v: str | None) -> str:
    if not v:
        return "not set"
    v2 = v.strip()
    extra = " (has surrounding spaces or quotes!)" if v2 != v or v2[:1] in "'\"" else ""
    return f"set, {len(v2)} characters{extra}"


async def probe(client: httpx.AsyncClient, name: str, method: str, url: str, **kw) -> None:
    t0 = time.perf_counter()
    try:
        r = await client.request(method, url, **kw)
        ms = int((time.perf_counter() - t0) * 1000)
        body = sanitize(r.text[:200].replace("\n", " "))
        print(f"  {name:<18} HTTP {r.status_code}  {ms} ms  {body if r.status_code >= 400 else ''}")
    except Exception as exc:  # noqa: BLE001 - diagnostic output
        ms = int((time.perf_counter() - t0) * 1000)
        print(f"  {name:<18} FAILED {type(exc).__name__}  {ms} ms  {sanitize(str(exc))[:200]}")


async def main() -> None:
    s = get_settings()
    print("Python", sys.version.split()[0], "| httpx", httpx.__version__, "| cwd", os.getcwd())
    print("Settings: timeout", s.http_timeout_seconds, "s, retries", s.http_max_retries)
    print("Keys: TAVILY_API_KEY", key_state(s.tavily_api_key), "| GEMINI_API_KEY", key_state(s.gemini_api_key),
          "| CONCEPT_DESK_GITHUB_TOKEN", key_state(s.github_token), "| SEMANTIC_SCHOLAR_API_KEY", key_state(s.semantic_scholar_api_key))
    print("Proxy/CA environment variables present:", [v for v in PROXY_VARS if os.environ.get(v)] or "none")
    print("httpx sees proxies via system settings:", bool(httpx._utils.get_environment_proxies()))  # type: ignore[attr-defined]

    scholar = SemanticScholarAdapter()
    enabled, reason = scholar.availability()
    if not enabled:
        print("Semantic Scholar not searched.", reason)
    print("\nDNS:")
    for host in ("api.tavily.com", "api.github.com", "api.openalex.org", "api.semanticscholar.org", "generativelanguage.googleapis.com"):
        if host == "api.semanticscholar.org" and not enabled:
            continue
        try:
            infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
            fams = sorted({"IPv6" if i[0] == socket.AF_INET6 else "IPv4" for i in infos})
            print(f"  {host:<36} {', '.join(fams)}  {infos[0][4][0]}")
        except Exception as exc:  # noqa: BLE001
            print(f"  {host:<36} FAILED {type(exc).__name__}: {exc}")

    print("\nRequests (same client settings as the app):")
    timeout = httpx.Timeout(s.http_timeout_seconds, connect=s.http_connect_timeout_seconds)
    print("Certificate trust: certifi" + (" + operating system store" if s.http_trust_os_store else " only"))
    async with httpx.AsyncClient(timeout=timeout, headers={"User-Agent": USER_AGENT}, follow_redirects=True, verify=ssl_context()) as c:
        tav = {"query": "idea validation tool", "max_results": 1}
        tav_headers = {"Authorization": f"Bearer {(s.tavily_api_key or '').strip()}"}
        gh_headers = {"Accept": "application/vnd.github+json"}
        if s.github_token:
            gh_headers["Authorization"] = f"Bearer {s.github_token.strip()}"
        await asyncio.gather(
            probe(c, "tavily", "POST", "https://api.tavily.com/search", json=tav, headers=tav_headers),
            probe(c, "github", "GET", "https://api.github.com/search/repositories", params={"q": "idea validation", "per_page": 1}, headers=gh_headers),
            probe(c, "openalex", "GET", "https://api.openalex.org/works", params={"search": "prior art search", "per-page": 1}),
        )
        if enabled:
            try:
                await scholar.search(c, "prior art search", 1)
                print("Semantic Scholar authenticated search succeeded")
            except Exception as exc:
                print("Semantic Scholar failed", type(exc).__name__, getattr(exc, "status", None))
        print("\nCore requests one at a time:")
        await probe(c, "tavily", "POST", "https://api.tavily.com/search", json=tav, headers=tav_headers)
        await probe(c, "github", "GET", "https://api.github.com/search/repositories", params={"q": "idea validation", "per_page": 1}, headers=gh_headers)


if __name__ == "__main__":
    asyncio.run(main())
