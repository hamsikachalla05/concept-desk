"""Language model providers: Gemini, and any OpenAI-compatible API (Groq, OpenRouter).

A provider makes exactly one HTTP request per `complete()` call and turns every failure
into a `ProviderError` with a `kind`. Retrying, falling back and caching are the router's
job (router.py). Error messages here never include prompts, model output or API keys.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

import logging

import httpx
from pydantic import BaseModel

from ..config import Settings, get_settings
from ..http import classify_transport_error, make_client
from .client import inline_schema

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

Tier = Literal["fast", "strong"]

# Short, mechanical tasks use the cheaper model; writing the report uses the stronger one.
TASK_TIER: dict[str, Tier] = {"understand": "fast", "interpret": "fast", "synthesise": "strong", "pdf_draft": "fast"}

ErrorKind = Literal[
    "rate_limit",  # temporary: worth a short wait
    "quota",  # daily or long-lived: do not retry
    "auth",  # bad key: off until restart
    "unavailable",  # 5xx, timeout or network
    "rejected",  # this request cannot succeed here (too large, unknown model, refused)
    "invalid",  # answer was not usable JSON
    "truncated",  # answer cut off at the output limit: asking again gets the same, so move on
]

# Anything a provider asks us to wait longer than this for counts as exhausted, not "busy".
LONG_WAIT_SECONDS = 60.0
UNKNOWN_QUOTA_COOLDOWN = 3600.0

_PER_DAY = re.compile(r"per[\s_-]?day|\b[RT]PD\b|\bdaily\b", re.I)
_PER_MINUTE = re.compile(r"per[\s_-]?min(ute)?|\b[RT]PM\b", re.I)


class ProviderError(Exception):
    def __init__(self, kind: ErrorKind, message: str, *, status: int | None = None, retry_after: float | None = None,
                 usage: Usage | None = None, timed_out: bool = False):
        super().__init__(message)
        self.timed_out = timed_out
        self.kind = kind
        self.status = status
        self.retry_after = retry_after
        self.usage = usage


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0

    def add(self, other: Usage | None) -> None:
        if other:
            self.input_tokens += other.input_tokens
            self.output_tokens += other.output_tokens
            self.total_tokens += other.total_tokens


@dataclass(frozen=True)
class Image:
    """A picture for a model that reads images (a PDF figure). Never logged."""

    mime: str
    data: bytes

    def b64(self) -> str:
        import base64

        return base64.b64encode(self.data).decode("ascii")


@dataclass
class Completion:
    text: str
    usage: Usage


def strict_schema(model: type[BaseModel]) -> dict[str, Any]:
    """JSON schema in the form OpenAI-style strict mode needs: closed objects, all fields required."""

    def walk(node: Any) -> Any:
        if isinstance(node, list):
            return [walk(n) for n in node]
        if not isinstance(node, dict):
            return node
        out = {k: walk(v) for k, v in node.items()}
        if out.get("type") == "object" and isinstance(out.get("properties"), dict):
            out["additionalProperties"] = False
            out["required"] = list(out["properties"])
        return out

    return walk(inline_schema(model))


def seconds_to_midnight_pacific(now: datetime | None = None) -> float:
    """Gemini's daily quotas reset at midnight Pacific time."""
    now = now or datetime.now(timezone.utc)
    try:
        from zoneinfo import ZoneInfo

        local = now.astimezone(ZoneInfo("America/Los_Angeles"))
    except Exception:  # noqa: BLE001 - no time zone database; standard time is at most an hour late
        local = now.astimezone(timezone(timedelta(hours=-8)))
    midnight = (local + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(60.0, (midnight - local).total_seconds())


def _error_body(resp: httpx.Response) -> dict[str, Any]:
    try:
        data = resp.json()
    except ValueError:
        return {}
    if isinstance(data, list) and data:
        data = data[0]
    err = data.get("error") if isinstance(data, dict) else None
    return err if isinstance(err, dict) else {"message": str(err or "")}


def _retry_after(resp: httpx.Response, err: dict[str, Any]) -> float | None:
    try:
        return max(0.0, float(resp.headers["retry-after"]))
    except (KeyError, ValueError):
        if "retry-after" in resp.headers:
            from email.utils import parsedate_to_datetime
            import time
            try:
                return max(0.0, parsedate_to_datetime(resp.headers["retry-after"]).timestamp() - time.time())
            except (TypeError, ValueError, OverflowError):
                pass
    for d in err.get("details") or []:  # Gemini: {"@type": ".../RetryInfo", "retryDelay": "37s"}
        m = re.fullmatch(r"(\d+(?:\.\d+)?)s", str(d.get("retryDelay", ""))) if isinstance(d, dict) else None
        if m:
            return float(m.group(1))
    return None


def _quota_ids(err: dict[str, Any]) -> str:
    ids = []
    for d in err.get("details") or []:
        if isinstance(d, dict):
            ids += [str(v.get("quotaId", "")) for v in d.get("violations") or [] if isinstance(v, dict)]
    return " ".join(ids)


def classify_429(provider: str, resp: httpx.Response, err: dict[str, Any]) -> ProviderError:
    """Temporary rate limit, or an allowance that is used up?

    Gemini says "You exceeded your current quota" for per-minute limits too, so its quota
    ids are read first and that wording only counts when nothing more specific is there.
    """
    wait = _retry_after(resp, err)
    ids = _quota_ids(err)
    message = f"{err.get('message', '')} {err.get('code', '')} {err.get('status', '')}"

    def exhausted(seconds: float, what: str) -> ProviderError:
        return ProviderError("quota", what, status=429, retry_after=seconds)

    daily = _PER_DAY.search(ids) or (not ids and _PER_DAY.search(message))
    if daily:
        return exhausted(seconds_to_midnight_pacific() if provider == "gemini" else max(wait or 0, UNKNOWN_QUOTA_COOLDOWN),
                         "daily quota used up")
    if wait is not None and wait > LONG_WAIT_SECONDS:
        return exhausted(wait, "quota used up")
    if ids or wait is not None or _PER_MINUTE.search(message):
        return ProviderError("rate_limit", "temporarily rate limited", status=429, retry_after=wait)
    if "quota" in message.lower():
        return exhausted(UNKNOWN_QUOTA_COOLDOWN, "quota used up")
    return ProviderError("rate_limit", "temporarily rate limited", status=429)


def error_from_response(provider: str, resp: httpx.Response, err: dict[str, Any] | None = None, status: int | None = None) -> ProviderError:
    err = _error_body(resp) if err is None else err
    code = status or resp.status_code
    if code == 429:
        return classify_429(provider, resp, err)
    blob = json.dumps(err, default=str)
    if code == 401 or (code == 403 and provider != "openrouter") or "API_KEY_INVALID" in blob or "API key not valid" in blob:
        return ProviderError("auth", f"access denied (HTTP {code})", status=code)
    if code == 402:
        return ProviderError("quota", "no credit left", status=code, retry_after=UNKNOWN_QUOTA_COOLDOWN)
    if code in (408, 409) or code >= 500:
        return ProviderError("unavailable", f"temporarily unavailable (HTTP {code})", status=code)
    if err.get("code") == "json_validate_failed":  # Groq: the model broke its own schema
        return ProviderError("invalid", "answer did not match the expected structure", status=code)
    if code == 413:
        return ProviderError("rejected", "request too large for this model's limits", status=code)
    return ProviderError("rejected", f"request not accepted (HTTP {code})", status=code)


class LLMProvider:
    """One configured provider. `turns` is the conversation so far as (role, text) pairs."""

    name: str
    label: str
    key_env: str
    # Gemini and Groq count quota per model; OpenRouter's free allowance is per account.
    quota_per_model = True

    def __init__(self, api_key: str | None, models: dict[Tier, str], http: httpx.AsyncClient | None = None):
        self.api_key = (api_key or "").strip()
        self.models = models
        self._http = http

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def model_for(self, task: str) -> str:
        return self.models[TASK_TIER.get(task, "strong")]

    def schema_text(self, model, schema):
        return json.dumps(inline_schema(schema), separators=(",", ":"))

    def supports_images(self, model: str) -> bool:
        """Whether this model accepts pictures. Only such models are ever sent one."""
        return False

    def _request(self, model: str, system: str, turns: list[str], schema: type[BaseModel],
                 images: list[Image] | None = None, *, max_output: int | None = None, tuned: bool = True) -> tuple[str, dict, dict]:
        """(url, headers, body). `tuned` adds the optional settings (thinking level, reasoning effort) that a model may refuse."""
        raise NotImplementedError

    def has_tuning(self, model: str) -> bool:
        """Whether _request adds optional settings that can be dropped if the model refuses them."""
        return False

    def request_limit(self, model: str) -> int | None:
        """The most tokens (input plus requested output) one request to this model may use, if known."""
        for item in get_settings().llm_request_token_limits.split(","):
            name, _, value = item.strip().rpartition("=")
            if name == f"{self.name}:{model}" and value.strip().isdigit():
                return int(value)
        return None

    def _read(self, data: dict[str, Any]) -> Completion:
        raise NotImplementedError

    async def complete(self, model: str, system: str, turns: list[str], schema: type[BaseModel], timeout: float,
                       images: list[Image] | None = None, *, max_output: int | None = None) -> Completion:
        if images and not self.supports_images(model):
            raise ProviderError("rejected", "this model does not accept images")
        tuned = self.has_tuning(model)
        try:
            return await self._complete_once(model, system, turns, schema, timeout, images, max_output, tuned)
        except ProviderError as exc:
            # A model that refuses an optional setting (an unknown thinking level, say) gets the plain request once.
            if tuned and exc.kind == "rejected" and exc.status in (400, 404, 422):
                return await self._complete_once(model, system, turns, schema, timeout, images, max_output, False)
            raise

    async def _complete_once(self, model: str, system: str, turns: list[str], schema: type[BaseModel], timeout: float,
                             images: list[Image] | None, max_output: int | None, tuned: bool) -> Completion:
        url, headers, body = self._request(model, system, turns, schema, images, max_output=max_output, tuned=tuned)
        client = self._http or make_client(timeout=timeout)
        try:
            resp = await client.post(url, headers=headers, json=body, timeout=httpx.Timeout(timeout, connect=min(10.0, timeout)))
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            kind, _ = classify_transport_error(exc)
            raise ProviderError("unavailable", "request timed out" if kind == "timeout" else f"could not be reached ({kind})",
                                timed_out=kind == "timeout") from None
        finally:
            if self._http is None:
                await client.aclose()
        if resp.status_code >= 400:
            raise error_from_response(self.name, resp)
        try:
            data = resp.json()
        except ValueError:
            raise ProviderError("unavailable", "returned a response that was not JSON", status=resp.status_code) from None
        if isinstance(data, dict) and isinstance(data.get("error"), dict):  # OpenRouter can wrap an error in HTTP 200
            raw = data["error"].get("code")
            raise error_from_response(self.name, resp, data["error"], raw if isinstance(raw, int) and raw >= 400 else 502)
        return self._read(data if isinstance(data, dict) else {})


class GeminiProvider(LLMProvider):
    name = "gemini"
    label = "Language model (Gemini)"
    key_env = "GEMINI_API_KEY"

    def supports_images(self, model):
        return True  # every Gemini model we use (flash, flash-lite) reads images

    def has_tuning(self, model):
        return bool(get_settings().gemini_thinking_level.strip())

    def _request(self, model, system, turns, schema, images=None, *, max_output=None, tuned=True):
        contents = [{"role": "user", "parts": [{"text": t}]} for t in turns]
        if images:  # pictures go with the first turn, after its text
            contents[0]["parts"] += [{"inline_data": {"mime_type": im.mime, "data": im.b64()}} for im in images]
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": contents,
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
                "responseJsonSchema": inline_schema(schema),
            },
        }
        if max_output:
            body["generationConfig"]["maxOutputTokens"] = max_output
        level = get_settings().gemini_thinking_level.strip()
        if tuned and level:  # structured answers need little thinking; unbounded thinking was what timed out
            body["generationConfig"]["thinkingConfig"] = {"thinkingLevel": level}
        return GEMINI_URL.format(model=model), {"x-goog-api-key": self.api_key, "Content-Type": "application/json"}, body

    def _read(self, data):
        u = data.get("usageMetadata") or {}
        usage = Usage(
            int(u.get("promptTokenCount") or 0),
            int(u.get("candidatesTokenCount") or 0) + int(u.get("thoughtsTokenCount") or 0),
            int(u.get("totalTokenCount") or 0),
        )
        if (data.get("promptFeedback") or {}).get("blockReason"):
            raise ProviderError("rejected", "the request was refused", usage=usage)
        cand = ((data.get("candidates") or [{}])[0]) if isinstance(data.get("candidates"), list) else {}
        if isinstance(cand, dict) and cand.get("finishReason") == "MAX_TOKENS":
            raise ProviderError("truncated", "the answer was cut off at the output limit", usage=usage)
        try:
            parts = data["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        except (KeyError, IndexError, TypeError, AttributeError):
            raise ProviderError("invalid", "returned no answer", usage=usage) from None
        return Completion(text, usage)


class OpenAICompatibleProvider(LLMProvider):
    """Groq and OpenRouter share OpenAI's chat completions format."""

    def __init__(self, name: str, label: str, key_env: str, url: str, api_key: str | None, models: dict[Tier, str],
                 json_schema_models: set[str], extra_body: dict[str, Any] | None = None, quota_per_model: bool = True,
                 http: httpx.AsyncClient | None = None, vision_models: set[str] | None = None):
        super().__init__(api_key, models, http)
        self.name, self.label, self.key_env, self.url = name, label, key_env, url
        self.json_schema_models = json_schema_models
        self.vision_models = vision_models or set()
        self.extra_body = extra_body or {}
        self.quota_per_model = quota_per_model

    def supports_images(self, model):
        return model in self.vision_models

    def schema_text(self, model, schema):
        shape = strict_schema(schema)
        if model in self.json_schema_models:
            return json.dumps(shape, separators=(",", ":"))
        return "Return one JSON object that matches this JSON schema exactly:\n" + json.dumps(shape)

    def has_tuning(self, model):
        return self.name == "openrouter" and bool(get_settings().openrouter_reasoning_effort.strip())

    def _request(self, model, system, turns, schema, images=None, *, max_output=None, tuned=True):
        shape = strict_schema(schema)
        if model in self.json_schema_models:
            fmt: dict[str, Any] = {"type": "json_schema", "json_schema": {"name": schema.__name__, "strict": True, "schema": shape}}
        else:  # plain JSON mode: the schema goes in the instructions, and Pydantic still checks the answer
            fmt = {"type": "json_object"}
            system = f"{system}\n\nReturn one JSON object that matches this JSON schema exactly:\n{json.dumps(shape)}"
        body: dict[str, Any] = {
            "model": model,
            "messages": [{"role": "system", "content": system}, *({"role": "user", "content": t} for t in turns)],
            "temperature": 0.2,
            "response_format": fmt,
            **self.extra_body,
        }
        if images:  # pictures go with the first turn, after its text
            body["messages"][1]["content"] = [{"type": "text", "text": turns[0]}, *(
                {"type": "image_url", "image_url": {"url": f"data:{im.mime};base64,{im.b64()}"}} for im in images)]
        if self.name == "groq" and model.startswith("openai/gpt-oss"):
            body["reasoning_effort"] = "low"  # reasoning tokens count against Groq's small per-minute allowance
        if max_output:
            body["max_tokens"] = max_output
        effort = get_settings().openrouter_reasoning_effort.strip()
        if tuned and self.name == "openrouter" and effort:  # hidden reasoning was most of the tokens a fallback answer cost
            body["reasoning"] = {"effort": effort}
        return self.url, {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}, body

    def _read(self, data):
        u = data.get("usage") or {}
        i, o = int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0)
        usage = Usage(i, o, int(u.get("total_tokens") or i + o))
        try:
            finish = data["choices"][0].get("finish_reason")
            text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError, AttributeError):
            finish, text = None, None
        if finish == "length":
            raise ProviderError("truncated", "the answer was cut off at the output limit", usage=usage)
        if not isinstance(text, str) or not text.strip():
            raise ProviderError("invalid", "returned no answer", usage=usage)
        return Completion(text, usage)


# Verified 11 Dec 2026: console.groq.com/docs/structured-outputs and openrouter.ai/api/v1/models
log = logging.getLogger("concept_desk.llm")
GROQ_JSON_SCHEMA_MODELS = {"openai/gpt-oss-20b", "openai/gpt-oss-120b", "qwen/qwen3.8-27b"}
OPENROUTER_JSON_SCHEMA_MODELS = {"meta/muse-ember-1.1:free", "nvidia/nemotron-3.5-super-vl:free"}


def all_providers(s: Settings | None = None, http: httpx.AsyncClient | None = None) -> list[LLMProvider]:
    """Every known provider in the configured order, whether or not it has a key."""
    s = s or get_settings()
    extra = {m.strip() for m in s.llm_json_schema_models.split(",") if m.strip()}
    # Groq's and OpenRouter's default models read text only; a model is sent pictures only if listed here.
    vision = {m.strip() for m in s.llm_vision_models.split(",") if m.strip()}
    known: dict[str, LLMProvider] = {
        "gemini": GeminiProvider(s.gemini_api_key, {"fast": s.gemini_model_fast or s.gemini_model, "strong": s.gemini_model_strong or s.gemini_model}, http),
        "groq": OpenAICompatibleProvider(
            "groq", "Language model fallback (Groq)", "GROQ_API_KEY", GROQ_URL, s.groq_api_key,
            {"fast": s.groq_model_fast, "strong": s.groq_model_strong}, GROQ_JSON_SCHEMA_MODELS | extra, http=http,
            vision_models=vision),
        "openrouter": OpenAICompatibleProvider(
            "openrouter", "Language model fallback (OpenRouter)", "OPENROUTER_API_KEY", OPENROUTER_URL, s.openrouter_api_key,
            {"fast": s.openrouter_model_fast, "strong": s.openrouter_model_strong}, OPENROUTER_JSON_SCHEMA_MODELS | extra,
            # "deny" routes only to hosts that do not store or train on prompts.
            extra_body={"provider": {"require_parameters": True,
                                     "data_collection": "allow" if s.openrouter_allow_data_collection else "deny"}},
            quota_per_model=False, http=http, vision_models=vision),
    }
    order = [n.strip().lower() for n in s.llm_provider_order.split(",")]
    return [known[n] for n in dict.fromkeys(order) if n in known]


def paid_models(s: Settings) -> list[str]:
    """Configured OpenRouter models that are not free ones. (Gemini and Groq bill only if billing is turned on for
    the key's account, which cannot be seen from here: use keys from accounts without billing. docs/DEPLOYMENT.md)"""
    return [m for m in (s.openrouter_model_fast, s.openrouter_model_strong) if m and not m.endswith(":free")]


def configured_providers(s: Settings | None = None, http: httpx.AsyncClient | None = None) -> list[LLMProvider]:
    s = s or get_settings()
    if s.llm_provider.lower() == "none":
        return []
    out = [p for p in all_providers(s, http) if p.configured]
    if s.llm_free_models_only and paid_models(s):
        log.warning("openrouter left out: model ids without ':free' are not allowed (LLM_FREE_MODELS_ONLY)")
        out = [p for p in out if p.name != "openrouter"]
    return out
