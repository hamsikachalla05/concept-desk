"""Language model fallback, caching, force refresh, deduplication and log privacy.

Every provider is mocked at the HTTP level; nothing here reaches the network.
"""

import asyncio
import json
import logging
import time
from datetime import datetime, timedelta, timezone

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app import cache
from app.config import get_settings
from app.db import LLMCacheRow, SearchCacheRow, init_db, reset_engine, session_scope
from app.llm import providers as prov
from app.llm import router as router_mod
from app.llm.client import LLMClient, LLMError, get_llm
from app.llm.prompts import LLMSynthesis
from app.llm.router import FallbackLLM
from app.research.adapters.base import Adapter, RawResult
from app.research.pipeline import ResearchPipeline
from app.schemas import IdeaIn, Report

from .factories import IDEA, adapters

GEMINI_FAST = prov.GEMINI_URL.format(model="gemini-3.5-flash-lite")
GEMINI_STRONG = prov.GEMINI_URL.format(model="gemini-3.5-flash")
KEYS = {"GEMINI_API_KEY": "fake-TESTSECRET-gemini", "GROQ_API_KEY": "fake-TESTSECRET-groq", "OPENROUTER_API_KEY": "fake-TESTSECRET-openrouter"}


class Answer(BaseModel):
    word: str
    note: str | None = None


def gemini_ok(value=None):
    return httpx.Response(200, json={
        "candidates": [{"content": {"parts": [{"text": json.dumps(value or {"word": "gemini"})}]}}],
        "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 4, "thoughtsTokenCount": 1, "totalTokenCount": 15}})


def openai_ok(value=None, text=None):
    return httpx.Response(200, json={
        "choices": [{"message": {"content": text if text is not None else json.dumps(value or {"word": "ok"})}}],
        "usage": {"prompt_tokens": 20, "completion_tokens": 5, "total_tokens": 25}})


def gemini_429(quota_id=None, delay=None, message="You exceeded your current quota, please check your plan."):
    details = []
    if quota_id:
        details.append({"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": [{"quotaId": quota_id}]})
    if delay:
        details.append({"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": delay})
    return httpx.Response(429, json={"error": {"code": 429, "message": message, "status": "RESOURCE_EXHAUSTED", "details": details}})


DAILY = gemini_429("GenerateRequestsPerDayPerProjectPerModel-FreeTier", "30s")


@pytest.fixture
def use(monkeypatch):
    """Set environment variables and re-read settings."""

    def _use(**env):
        for k, v in env.items():
            monkeypatch.setenv(k, str(v))
        get_settings.cache_clear()

    return _use


@pytest.fixture
def keys(use):
    use(**KEYS)


@pytest.fixture
def caching(use):
    use(CACHE_ENABLED="true")
    reset_engine()
    init_db()
    db = session_scope()
    db.query(LLMCacheRow).delete()
    db.query(SearchCacheRow).delete()
    db.commit()
    db.close()


@pytest.fixture
def naps(monkeypatch):
    """Record retry waits instead of sleeping."""
    waits = []

    async def nap(seconds):
        waits.append(seconds)

    class _Asyncio:
        sleep = staticmethod(nap)

        def __getattr__(self, name):
            return getattr(asyncio, name)

    monkeypatch.setattr(router_mod, "asyncio", _Asyncio())
    return waits


def ask(llm, task="understand", prompt="hello", **kw):
    return llm.generate("system", prompt, Answer, task=task, **kw)


# ------------------------------------------------------------------ rate limits and quotas


@respx.mock
async def test_temporary_rate_limit_is_retried_and_honours_retry_after(keys, naps):
    route = respx.post(GEMINI_FAST).mock(side_effect=[gemini_429("GenerateRequestsPerMinutePerProjectPerModel-FreeTier", "3s"), gemini_ok()])
    llm = get_llm()
    assert (await ask(llm)).word == "gemini"
    assert route.call_count == 2 and naps == [3.0]
    assert [c.outcome for c in llm.generation().calls] == ["ok"]


@respx.mock
async def test_rate_limit_retries_are_bounded_then_fall_back(keys, naps):
    g = respx.post(GEMINI_FAST).mock(return_value=httpx.Response(429, json={"error": {"message": "Too many requests"}}))
    q = respx.post(prov.GROQ_URL).mock(return_value=openai_ok({"word": "groq"}))
    assert (await ask(get_llm())).word == "groq"
    assert g.call_count == 3 and q.call_count == 1
    assert len(naps) == 2 and naps[0] < naps[1]  # exponential


@respx.mock
async def test_daily_quota_is_not_retried_and_is_remembered(keys, naps):
    g = respx.post(GEMINI_FAST).mock(return_value=DAILY)
    q = respx.post(prov.GROQ_URL).mock(return_value=openai_ok({"word": "groq"}))
    assert (await ask(get_llm())).word == "groq"
    llm = get_llm()  # a later report in the same process
    assert (await ask(llm, prompt="another")).word == "groq"
    assert g.call_count == 1 and q.call_count == 2 and naps == []
    first, second = llm.generation().calls
    assert (first.provider, first.outcome) == ("gemini", "skipped") and "quota" in first.reason
    assert second.provider == "groq" and second.total_tokens == 25


@respx.mock
async def test_daily_quota_of_one_gemini_model_does_not_switch_off_the_other(keys, naps):
    respx.post(GEMINI_FAST).mock(return_value=DAILY)
    respx.post(GEMINI_STRONG).mock(return_value=gemini_ok())
    respx.post(prov.GROQ_URL).mock(return_value=openai_ok({"word": "groq"}))
    llm = get_llm()
    assert (await ask(llm, "understand")).word == "groq"
    assert (await ask(llm, "synthesise")).word == "gemini"


@pytest.mark.parametrize("response,kind", [
    (gemini_429("GenerateRequestsPerDayPerProjectPerModel-FreeTier", "20s"), "quota"),
    (gemini_429("GenerateRequestsPerMinutePerProjectPerModel-FreeTier", "20s"), "rate_limit"),
    (gemini_429(), "quota"),
    (httpx.Response(429, headers={"retry-after": "7"}, json={"error": {"message": "Rate limit reached on tokens per minute (TPM)"}}), "rate_limit"),
    (httpx.Response(429, headers={"retry-after": "900"}, json={"error": {"message": "Rate limit reached"}}), "quota"),
    (httpx.Response(429, json={"error": {"message": "Rate limit exceeded: free-models-per-day", "code": 429}}), "quota"),
    (httpx.Response(429, json={"error": {"message": "Rate limit exceeded: free-models-per-min", "code": 429}}), "rate_limit"),
    (httpx.Response(429, text="slow down"), "rate_limit"),
])
def test_temporary_limits_and_exhausted_quotas_are_told_apart(response, kind):
    assert prov.error_from_response("gemini", response).kind == kind


def test_gemini_daily_quota_waits_until_midnight_pacific():
    now = datetime(2026, 12, 11, 20, 0, tzinfo=timezone.utc)  # noon in California
    assert abs(prov.seconds_to_midnight_pacific(now) - 12 * 3600) < 1


@respx.mock
async def test_quota_block_expires(keys, naps, monkeypatch):
    g = respx.post(GEMINI_FAST).mock(side_effect=[gemini_429(), gemini_ok()])
    respx.post(prov.GROQ_URL).mock(return_value=openai_ok())
    await ask(get_llm())
    real = time.time
    monkeypatch.setattr(router_mod.time, "time", lambda: real() + 3700)
    assert (await ask(get_llm(), prompt="later")).word == "gemini"
    assert g.call_count == 2


@respx.mock
async def test_bad_key_disables_only_that_provider(keys, naps):
    g = respx.post(GEMINI_FAST).mock(return_value=httpx.Response(400, json={"error": {"message": "API key not valid", "status": "INVALID_ARGUMENT"}}))
    respx.post(prov.GROQ_URL).mock(return_value=openai_ok({"word": "groq"}))
    for p in ("a", "b"):
        assert (await ask(get_llm(), prompt=p)).word == "groq"
    assert g.call_count == 1


@respx.mock
async def test_an_outage_gets_one_retry_but_a_timeout_moves_on(keys, naps):
    """A quick 503 is often momentary; a request that ran out of time would only do so again (twice the wait)."""
    g = respx.post(GEMINI_FAST).mock(return_value=httpx.Response(503))
    q = respx.post(prov.GROQ_URL).mock(side_effect=httpx.ReadTimeout("slow"))
    o = respx.post(prov.OPENROUTER_URL).mock(return_value=openai_ok({"word": "openrouter"}))
    assert (await ask(get_llm())).word == "openrouter"
    assert (g.call_count, q.call_count, o.call_count) == (2, 1, 1)


@respx.mock
async def test_a_slow_503_moves_on_without_retry(keys, naps, monkeypatch):
    """A 503 that took 41 s to arrive is not retried: another try would likely cost as long again."""
    clock = [1000.0]
    monkeypatch.setattr(router_mod, "_clock", lambda: clock[0])

    def slow(request):
        clock[0] += 41.0
        return httpx.Response(503)

    g = respx.post(GEMINI_FAST).mock(side_effect=slow)
    respx.post(prov.GROQ_URL).mock(return_value=openai_ok({"word": "groq"}))
    assert (await ask(get_llm())).word == "groq"
    assert g.call_count == 1


def test_retry_rule_for_transient_errors():
    llm = FallbackLLM([])
    llm._started, llm.budget, llm.spent, llm.deadline = time.monotonic(), 120.0, 0.0, None
    err = prov.ProviderError("unavailable", "503", status=503)
    p = type("P", (), {"name": "x"})()
    assert llm._retry_delay(p, "m", err, 0, 0, 0, elapsed=0.4) == 1.0   # quick: one retry
    assert llm._retry_delay(p, "m", err, 0, 0, 0, elapsed=12.0) is None  # slow: move on
    assert llm._retry_delay(p, "m", err, 0, 1, 0, elapsed=0.4) is None   # already retried once
    llm.budget = 1.5
    assert llm._retry_delay(p, "m", err, 0, 0, 0, elapsed=0.4) is None   # not enough time left for another try
    timed = prov.ProviderError("unavailable", "timed out", timed_out=True)
    llm.budget = 120.0
    assert llm._retry_delay(p, "m", timed, 0, 0, 0, elapsed=0.1) is None


@respx.mock
async def test_too_large_for_one_provider_moves_on_without_retry(use, naps):
    use(GROQ_API_KEY=KEYS["GROQ_API_KEY"], OPENROUTER_API_KEY=KEYS["OPENROUTER_API_KEY"])
    q = respx.post(prov.GROQ_URL).mock(return_value=httpx.Response(413, json={"error": {"message": "Request too large"}}))
    respx.post(prov.OPENROUTER_URL).mock(return_value=openai_ok({"word": "openrouter"}))
    assert (await ask(get_llm())).word == "openrouter"
    assert q.call_count == 1


@respx.mock
async def test_openrouter_error_inside_http_200_is_an_error(use, naps):
    use(OPENROUTER_API_KEY=KEYS["OPENROUTER_API_KEY"])
    respx.post(prov.OPENROUTER_URL).mock(return_value=httpx.Response(200, json={"error": {"code": 429, "message": "free-models-per-day"}}))
    with pytest.raises(LLMError):
        await ask(get_llm())


# ------------------------------------------------------------------ malformed answers


@respx.mock
async def test_invalid_json_is_repaired_once(keys, naps):
    respx.post(GEMINI_FAST).mock(return_value=DAILY)
    q = respx.post(prov.GROQ_URL).mock(side_effect=[openai_ok(text="sorry, no JSON"), openai_ok({"word": "fixed"})])
    llm = get_llm()
    assert (await ask(llm)).word == "fixed"
    assert q.call_count == 2
    assert llm.generation().calls[-1].total_tokens == 50  # both attempts are counted


@respx.mock
async def test_still_invalid_after_repair_goes_to_the_next_provider(keys, naps):
    respx.post(GEMINI_FAST).mock(return_value=DAILY)
    q = respx.post(prov.GROQ_URL).mock(return_value=openai_ok({"wrong": "shape"}))
    o = respx.post(prov.OPENROUTER_URL).mock(return_value=openai_ok({"word": "openrouter"}))
    assert (await ask(get_llm())).word == "openrouter"
    assert q.call_count == 2 and o.call_count == 1


@respx.mock
async def test_a_blank_reading_of_the_sources_is_not_an_answer(keys, naps):
    """Seen in a live run: every list empty, which would have become "no competitors found"."""
    from app.llm.prompts import LLMInterpretation
    blank = {"competitors": [], "papers": [], "repositories": [], "needs": [], "irrelevant_web": []}
    respx.post(GEMINI_FAST).mock(return_value=DAILY)
    q = respx.post(prov.GROQ_URL).mock(return_value=openai_ok(blank))
    o = respx.post(prov.OPENROUTER_URL).mock(return_value=openai_ok({**blank, "irrelevant_web": ["S1"]}))
    out = await get_llm().generate("sys", "prompt", LLMInterpretation, task="interpret")
    assert out.irrelevant_web == ["S1"] and q.call_count == 2 and o.call_count == 1


@respx.mock
async def test_malformed_answers_from_everyone_are_never_accepted(keys, naps, caching):
    respx.post(GEMINI_FAST).mock(return_value=gemini_ok({"wrong": 1}))
    respx.post(prov.GROQ_URL).mock(return_value=openai_ok(text="{"))
    respx.post(prov.OPENROUTER_URL).mock(return_value=openai_ok(text=""))
    with pytest.raises(LLMError):
        await ask(get_llm())


# ------------------------------------------------------------------ configuration


async def test_no_keys_means_no_model_and_the_app_still_runs():
    llm = get_llm()
    assert llm.enabled is False and llm.generation() is None
    with pytest.raises(LLMError):
        await ask(llm)


@respx.mock
async def test_any_single_key_is_enough(use):
    use(OPENROUTER_API_KEY=KEYS["OPENROUTER_API_KEY"])
    respx.post(prov.OPENROUTER_URL).mock(return_value=openai_ok({"word": "openrouter"}))
    assert (await ask(get_llm())).word == "openrouter"


def test_order_and_off_switch_are_configurable(keys, use):
    use(LLM_PROVIDER_ORDER="openrouter, groq, unknown")
    assert [p.name for p in get_llm().providers] == ["openrouter", "groq"]
    use(LLM_PROVIDER="none")
    assert get_llm().enabled is False


@respx.mock
async def test_task_complexity_picks_the_model(keys, use):
    use(LLM_PROVIDER_ORDER="groq")
    route = respx.post(prov.GROQ_URL).mock(return_value=openai_ok())
    for task in ("understand", "interpret", "synthesise"):
        await ask(get_llm(), task)
    assert [json.loads(c.request.content)["model"] for c in route.calls] == ["openai/gpt-oss-20b", "openai/gpt-oss-20b", "openai/gpt-oss-120b"]


@respx.mock
async def test_structured_output_request_for_each_provider(keys, naps):
    g = respx.post(GEMINI_FAST).mock(return_value=DAILY)
    q = respx.post(prov.GROQ_URL).mock(return_value=httpx.Response(413))
    o = respx.post(prov.OPENROUTER_URL).mock(return_value=openai_ok())
    await ask(get_llm())
    gb, qb, ob = (json.loads(r.calls[0].request.content) for r in (g, q, o))
    assert gb["generationConfig"]["responseJsonSchema"]["properties"]
    strict = qb["response_format"]["json_schema"]
    assert strict["strict"] is True
    assert strict["schema"]["additionalProperties"] is False and strict["schema"]["required"] == ["word", "note"]
    assert ob["response_format"] == {"type": "json_object"} and '"word"' in ob["messages"][0]["content"]
    assert ob["provider"]["data_collection"] == "deny"  # private unless switched on


def test_strict_schema_closes_every_object_of_the_real_report_model():
    def objects(node):
        if isinstance(node, dict):
            if node.get("type") == "object" and "properties" in node:
                yield node
            for v in node.values():
                yield from objects(v)
        elif isinstance(node, list):
            for v in node:
                yield from objects(v)

    found = list(objects(prov.strict_schema(LLMSynthesis)))
    assert len(found) > 5
    assert all(o["additionalProperties"] is False and o["required"] == list(o["properties"]) for o in found)


# ------------------------------------------------------------------ time limits


@respx.mock
async def test_run_budget_stops_calling_models(keys, use):
    use(LLM_RUN_BUDGET_SECONDS="0")
    g = respx.post(GEMINI_FAST).mock(return_value=gemini_ok())
    with pytest.raises(LLMError, match="ran out"):
        await ask(get_llm())
    assert g.call_count == 0


@respx.mock
async def test_slow_provider_is_cut_off_by_the_budget(keys, use):
    use(LLM_RUN_BUDGET_SECONDS="0.3")

    async def slow(request):
        await asyncio.sleep(5)
        return gemini_ok()

    respx.post(GEMINI_FAST).mock(side_effect=slow)
    t0 = time.monotonic()
    with pytest.raises(LLMError):
        await ask(get_llm())
    assert time.monotonic() - t0 < 2


async def test_whole_report_has_a_time_limit(use, monkeypatch):
    use(REPORT_MAX_SECONDS="0.2")
    reset_engine()
    init_db()
    from app.db import Analysis, Idea
    from app.routers import analyses

    class Slow:
        async def run(self, idea):
            await asyncio.sleep(10)

    monkeypatch.setattr(analyses, "pipeline_factory", lambda progress=None: Slow())
    db = session_scope()
    idea = Idea(desk_id="desk-time-0001", **IDEA.model_dump())
    db.add(idea)
    db.flush()
    a = Analysis(idea_id=idea.id, desk_id="desk-time-0001", status="queued", progress=[])
    db.add(a)
    db.commit()
    aid = a.id
    db.close()
    await analyses._run_analysis(aid)
    db = session_scope()
    a = db.get(Analysis, aid)
    assert a.status == "failed" and "too long" in a.error and a.report is None
    db.close()


async def test_a_source_that_never_answers_does_not_hold_up_the_report(use):
    use(SEARCH_STAGE_MAX_SECONDS="0.2")

    class Stuck(Adapter):
        provider, source_type, label = "tavily", "web", "Web"

        async def search(self, client, query, limit):
            await asyncio.sleep(10)

    r = await ResearchPipeline(adapters=[Stuck(), *adapters()[1:]], llm=LLMClient(), verify_urls=False).run(IDEA)
    st = next(p for p in r.limitations.providers if p.provider == "tavily")
    assert st.queries_failed == 1 and "stopped after" in st.last_error
    assert r.open_source and r.research


# ------------------------------------------------------------------ complete failure


@respx.mock
async def test_every_provider_failing_gives_an_evidence_only_report(keys, naps):
    respx.post(url__startswith="https://generativelanguage").mock(return_value=DAILY)
    respx.post(prov.GROQ_URL).mock(return_value=httpx.Response(500))
    respx.post(prov.OPENROUTER_URL).mock(return_value=httpx.Response(401))
    failed = await ResearchPipeline(adapters=adapters(), llm=get_llm(), verify_urls=False).run(IDEA)
    plain = await ResearchPipeline(adapters=adapters(), llm=LLMClient(), verify_urls=False).run(IDEA)
    assert failed.mode == "evidence_only" and failed.llm_used is False
    # exactly the same evidence as with no model at all: nothing was invented to fill the gap
    assert [(s.id, s.url, s.excerpt) for s in failed.sources] == [(s.id, s.url, s.excerpt) for s in plain.sources]
    assert [c.model_dump() for c in failed.executive_summary[1:]] == [c.model_dump() for c in plain.executive_summary[1:]]
    ids = {s.id for s in failed.sources}
    for claim in [*failed.executive_summary, *failed.gaps, *failed.final_assessment]:
        assert set(claim.source_ids) <= ids
        assert claim.label != "VERIFIED" or claim.source_ids


SYNTH_LIE = {
    "executive_summary": [{"text": "FakeCorp leads with 90% market share.", "label": "VERIFIED", "source_ids": ["S99"]}],
    "problem_audience": [], "novelty_statement": {"text": "No close matches.", "label": "INFERRED", "source_ids": []},
    "feasibility_factors": [], "external_apis": [], "data_dependencies": [], "bottlenecks": [], "security": [],
    "effort_estimate": {"text": "Moderate.", "label": "INFERRED", "source_ids": []}, "stack": [], "gaps": [], "differentiation": [],
    "mvp_summary": "", "mvp_features": [], "mvp_out_of_scope": [], "mvp_architecture": [], "roadmap": [], "risks": [], "final_assessment": [],
}


@respx.mock
async def test_fallback_providers_get_the_same_evidence_checks(use, naps):
    # Isolate evidence checks from request ceilings and the new rolling minute allowance.
    use(GROQ_API_KEY=KEYS["GROQ_API_KEY"], LLM_REQUEST_TOKEN_LIMITS="",
        LLM_CAPABILITIES=json.dumps({f"groq:openai/gpt-oss-{size}b": {"tpm": None} for size in (20, 120)}))

    def reply(request):
        name = json.loads(request.content)["response_format"]["json_schema"]["name"]
        return {"LLMInterpretation": openai_ok({"competitors": [{"source_id": "S1", "name": "FakeCorp", "kind": "direct", "description": "x",
                                                                 "features_matched": []}], "papers": []}),
                "LLMSynthesis": openai_ok(SYNTH_LIE)}.get(name, httpx.Response(413))

    respx.post(prov.GROQ_URL).mock(side_effect=reply)
    r = await ResearchPipeline(adapters=adapters(), llm=get_llm(), verify_urls=False).run(IDEA)
    assert all(c.name != "FakeCorp" for c in r.competitors)
    lie = next(c for c in r.executive_summary if "FakeCorp" in c.text)
    assert lie.label == "UNVERIFIED" and lie.source_ids == []
    assert {c.provider for c in r.generation.calls} == {"groq"}


# ------------------------------------------------------------------ model answer cache


@respx.mock
async def test_cache_hit_makes_no_request(keys, caching):
    g = respx.post(GEMINI_FAST).mock(return_value=gemini_ok())
    await ask(get_llm())
    llm = get_llm()
    assert (await ask(llm)).word == "gemini"
    assert g.call_count == 1
    gen = llm.generation()
    assert gen.cache_hits == 1 and gen.total_tokens == 0


@respx.mock
async def test_force_refresh_ignores_the_cache_but_updates_it(keys, caching):
    respx.post(GEMINI_FAST).mock(side_effect=[gemini_ok({"word": "old"}), gemini_ok({"word": "new"})])
    await ask(get_llm())
    llm = get_llm()
    llm.force_refresh = True
    assert (await ask(llm)).word == "new"
    assert (await ask(get_llm())).word == "new"


@respx.mock
async def test_expired_and_malformed_cache_entries_are_ignored(keys, caching):
    g = respx.post(GEMINI_FAST).mock(return_value=gemini_ok())
    await ask(get_llm())
    db = session_scope()
    db.query(LLMCacheRow).one().payload = {"not": "an answer"}
    db.commit()
    await ask(get_llm())
    assert g.call_count == 2
    db.expire_all()
    db.query(LLMCacheRow).one().expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.commit()
    db.close()
    await ask(get_llm())
    assert g.call_count == 3


def test_cache_key_depends_on_everything_that_changes_the_answer():
    base = dict(provider="gemini", model="m", prompt_version="1", schema=Answer, system="s", prompt="My idea", evidence=[["S1", "u", "e"]])

    class Other(BaseModel):
        word: str

    key = cache.llm_key(**base)
    assert cache.llm_key(**{**base, "prompt": "  my   IDEA "}) == key  # normalised
    changes = {"provider": "groq", "model": "n", "prompt_version": "2", "schema": Other, "system": "t", "prompt": "Other idea",
               "evidence": [["S1", "u", "changed"]]}
    assert len({key, *(cache.llm_key(**{**base, k: v}) for k, v in changes.items())}) == len(changes) + 1


@respx.mock
async def test_broken_cache_never_breaks_a_run(keys, use, monkeypatch, caplog):
    use(CACHE_ENABLED="true")

    def broken():
        raise RuntimeError("no database: secret idea text")

    monkeypatch.setattr(cache, "session_scope", broken)
    respx.post(GEMINI_FAST).mock(return_value=gemini_ok())
    assert (await ask(get_llm())).word == "gemini"
    assert "secret idea text" not in caplog.text


# ------------------------------------------------------------------ duplicate requests


@respx.mock
async def test_identical_concurrent_requests_share_one_call(keys):
    async def slow(request):
        await asyncio.sleep(0.05)
        return gemini_ok()

    g = respx.post(GEMINI_FAST).mock(side_effect=slow)
    llms = [get_llm() for _ in range(5)]
    out = await asyncio.gather(*(ask(x) for x in llms))
    assert {o.word for o in out} == {"gemini"} and g.call_count == 1
    assert sum(x.generation().total_tokens for x in llms) == 15  # counted once


async def test_one_caller_giving_up_does_not_cancel_the_others():
    flight = cache.SingleFlight()
    started = 0

    async def work():
        nonlocal started
        started += 1
        await asyncio.sleep(0.1)
        return "done"

    first = asyncio.ensure_future(flight.run("k", work))
    await asyncio.sleep(0.01)
    second = asyncio.ensure_future(flight.run("k", work))
    await asyncio.sleep(0.01)
    first.cancel()
    assert await second == ("done", True) and started == 1


class CountingAdapter(Adapter):
    provider, source_type, label, cacheable = "github", "github", "GitHub", True

    def __init__(self, results=True):
        self.calls, self.results = 0, results

    async def search(self, client, query, limit):
        self.calls += 1
        await asyncio.sleep(0.02)
        return [RawResult("acme/x", "https://github.com/acme/x", "text", {"stars": 1})] if self.results else []


async def test_search_cache_hit_force_refresh_and_sharing(caching):
    a = CountingAdapter()
    (one, c1), (_, c2) = await asyncio.gather(cache.cached_search(a, None, "Q  x", 5), cache.cached_search(a, None, "q x", 5))
    assert a.calls == 1 and not c1 and not c2
    hit, cached = await cache.cached_search(a, None, "q x", 5)
    assert cached and a.calls == 1 and hit[0].url == one[0].url and hit[0].metadata == {"stars": 1}
    assert abs(hit[0].retrieved_at - one[0].retrieved_at) < timedelta(seconds=1)  # the true retrieval time is kept
    await cache.cached_search(a, None, "q x", 6)
    _, cached = await cache.cached_search(a, None, "q x", 5, force_refresh=True)
    assert a.calls == 3 and not cached


async def test_empty_searches_and_test_doubles_are_not_cached(caching):
    a = CountingAdapter(results=False)
    for _ in range(2):
        await cache.cached_search(a, None, "q", 5)
    assert a.calls == 2
    fake = adapters()[1]
    for _ in range(2):
        await cache.cached_search(fake, None, "study", 5)
    assert len(fake.calls) == 2


# ------------------------------------------------------------------ API

DESK = {"Cookie": "cd_session=e7403ad96b1f4c28a5d719f8c2e06b43e7403ad96b1"}
BODY = {"title": "Dup Test Planner", "description": "A study schedule planner for university students with exam reminders.", "category": "software"}


@pytest.fixture
def api(monkeypatch):
    reset_engine()
    init_db()
    from app import main
    from app.routers import analyses
    analyses._limiter = None
    seen = []

    def factory(progress=None):
        p = ResearchPipeline(adapters=adapters(), llm=LLMClient(), verify_urls=False, progress=progress)
        real = p.run

        async def run(idea):
            seen.append(p.force_refresh)
            await asyncio.sleep(0.2)
            return await real(idea)

        p.run = run
        return p

    monkeypatch.setattr(analyses, "pipeline_factory", factory)
    with TestClient(main.app) as c:
        yield c, seen


def finish(c, aid):
    for _ in range(100):
        r = c.get(f"/api/analyses/{aid}", headers=DESK).json()
        if r["status"] in ("completed", "failed"):
            return r
        time.sleep(0.05)
    raise AssertionError("did not finish")


def test_double_submit_returns_the_analysis_already_running(api):
    c, seen = api
    a = c.post("/api/analyses", json=BODY, headers=DESK)
    b = c.post("/api/analyses", json={**BODY, "title": "  dup test   PLANNER"}, headers=DESK)
    other = c.post("/api/analyses", json=BODY, headers={"Cookie": "cd_session=0b96d7e153ac4f088d2be41c7a95f6300b96d7e153a"})
    assert a.status_code == b.status_code == 202
    assert a.json()["id"] == b.json()["id"] != other.json()["id"]
    finish(c, a.json()["id"])
    again = c.post(f"/api/analyses/{a.json()['id']}/rerun", headers=DESK)  # finished, so a new run; no body needed
    assert again.json()["id"] != a.json()["id"]
    finish(c, again.json()["id"])
    assert seen == [False, False, False]


def test_force_refresh_reaches_the_pipeline(api):
    c, seen = api
    a = c.post("/api/analyses", json={**BODY, "force_refresh": True}, headers=DESK).json()
    assert "force_refresh" not in finish(c, a["id"])["idea"]
    r = c.post(f"/api/analyses/{a['id']}/rerun", json={"force_refresh": True}, headers=DESK).json()
    finish(c, r["id"])
    assert seen == [True, True]


def test_deleting_an_analysis_deletes_its_saved_answers(api, caching):
    c, _ = api
    a = c.post("/api/analyses", json=BODY, headers=DESK).json()
    finish(c, a["id"])
    tag = cache.idea_fingerprint(IdeaIn(**BODY))
    cache.put_llm_result("k" * 64, {"word": "x"}, provider="gemini", model="m", task="understand", tag=tag)
    assert cache.get_llm_result("k" * 64)
    assert c.delete(f"/api/analyses/{a['id']}", headers=DESK).status_code == 204
    assert cache.get_llm_result("k" * 64) is None


def test_health_lists_providers_without_keys_or_nagging_about_fallbacks(api, use):
    c, _ = api
    use(GEMINI_API_KEY=KEYS["GEMINI_API_KEY"])
    r = c.get("/api/health")
    assert KEYS["GEMINI_API_KEY"] not in r.text
    body = r.json()
    assert [(p["provider"], p["available"]) for p in body["llm_providers"]] == [("gemini", True), ("groq", False), ("openrouter", False)]
    assert not any(cap["provider"] in ("groq", "openrouter") for cap in body["capabilities"])


def test_reports_saved_before_this_change_still_load():
    assert Report.model_fields["generation"].default is None


# ------------------------------------------------------------------ privacy


@respx.mock
async def test_logs_hold_usage_but_no_ideas_prompts_or_keys(keys, naps, caplog):
    secret = IdeaIn(title="Zebrafish Moonbase Concierge", description="A confidential zebrafish moonbase concierge for lunar tourists.",
                    category="software")
    echo = "Zebrafish " + KEYS["GEMINI_API_KEY"]
    respx.post(url__startswith="https://generativelanguage").mock(return_value=httpx.Response(400, json={"error": {"message": echo}}))
    respx.post(prov.GROQ_URL).mock(return_value=openai_ok({"zebrafish": "moonbase"}))
    respx.post(prov.OPENROUTER_URL).mock(return_value=openai_ok(text="moonbase zebrafish"))
    with caplog.at_level(logging.DEBUG, logger="concept_desk"):
        await ResearchPipeline(adapters=adapters(), llm=get_llm(), verify_urls=False).run(secret)
    ours = "\n".join(r.getMessage() + (r.exc_text or "") for r in caplog.records if r.name.startswith("concept_desk")).lower()
    for word in ("zebrafish", "moonbase", "testsecret"):
        assert word not in ours
    for part in ("provider=groq", "task=understand", "prompt_version=", "cache=miss", "outcome=failed", "tokens_total="):
        assert part in ours


def test_request_urls_are_not_logged():
    from app import main  # noqa: F401
    for name in ("httpx", "httpcore", "uvicorn.access"):
        assert logging.getLogger(name).level >= logging.WARNING


def test_router_is_one_per_report(keys):
    assert isinstance(get_llm(), FallbackLLM) and get_llm() is not get_llm()


@respx.mock
async def test_when_every_model_fails_the_reason_names_each_provider_without_keys(keys, naps):
    respx.post(GEMINI_FAST).mock(return_value=DAILY)
    respx.post(prov.GROQ_URL).mock(return_value=httpx.Response(400, json={"error": {"code": "json_validate_failed", "message": "bad json"}}))
    respx.post(prov.OPENROUTER_URL).mock(side_effect=httpx.ReadTimeout("slow"))
    with pytest.raises(LLMError) as err:
        await ask(get_llm())
    msg = str(err.value)
    assert "gemini" in msg and "groq" in msg and "openrouter" in msg
    assert "quota" in msg and "expected structure" in msg and "timed out" in msg
    assert "TESTSECRET" not in msg
