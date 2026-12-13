"""Pipeline behaviour: failures, missing credentials, coverage disclosure, scoring."""

import httpx
import pytest
import respx

from app.http import UpstreamError, request_json
from app.llm.client import LLMClient
from app.research.adapters.github import GitHubAdapter
from app.research.adapters.semantic_scholar import SemanticScholarAdapter
from app.research.fakes import FakeLLM
from app.research.pipeline import ResearchPipeline
from app.research.understanding import heuristic_profile

from .factories import IDEA, adapters, failing


async def run(**kw):
    llm = kw.pop("llm", LLMClient())
    return await ResearchPipeline(adapters=adapters(**kw), llm=llm, verify_urls=False).run(IDEA)


@pytest.mark.asyncio
async def test_full_run_produces_every_section():
    r = await run()
    assert r.mode == "evidence_only" and not r.llm_used
    assert r.competitors and r.open_source and r.research
    assert {s.key for s in r.scores} == {"similarity", "differentiation", "feasibility", "research", "opportunity"}
    for part in (r.executive_summary, r.problem_audience, r.gaps, r.differentiation, r.mvp.features, r.roadmap, r.risks, r.final_assessment):
        assert part
    # listicle pages are not treated as competitors
    assert all("Top 10" not in c.name for c in r.competitors)
    # competitor rows reference registered sources
    ids = {s.id for s in r.sources}
    assert all(c.source_ids[0] in ids for c in r.competitors)


@pytest.mark.asyncio
async def test_api_failure_is_recorded_and_disclosed():
    r = await run(github_error=failing("github", 503))
    gh = next(p for p in r.limitations.providers if p.provider == "github")
    assert gh.queries_failed >= 1 and gh.queries_ok == 0
    assert r.open_source == []
    assert any("GitHub" in n and "failed" in n for n in r.limitations.notes)
    assert any(s.provider == "github" and s.status == "failed" for s in r.limitations.searches)


@pytest.mark.asyncio
async def test_auth_failure_stops_further_queries_for_that_provider():
    ad = adapters(github_error=failing("github", 403))
    await ResearchPipeline(adapters=ad, llm=LLMClient(), verify_urls=False).run(IDEA)
    assert len(ad[1].calls) == 1


@pytest.mark.asyncio
async def test_missing_web_credentials_are_explicit():
    r = await run(web_available=False)
    tav = next(p for p in r.limitations.providers if p.provider == "tavily")
    assert tav.available is False
    assert r.competitors == []
    assert all(s.status == "skipped" for s in r.limitations.searches if s.provider == "tavily")
    assert any("TAVILY_API_KEY" in n for n in r.limitations.notes)
    assert r.executive_summary[0].label == "UNVERIFIED"  # competitors unknown, not "none exist"
    sim = next(s for s in r.scores if s.key == "similarity")
    assert sim.confidence == "low" and "Web search unavailable" in sim.method


@pytest.mark.asyncio
async def test_nothing_found_is_not_found_not_original():
    r = await run(web=False, papers=False)
    text = r.novelty.statement.text.lower()
    assert "never been built" not in text and "original" not in text
    assert r.novelty.statement.label in ("NOT_FOUND", "INFERRED")


@pytest.mark.asyncio
async def test_llm_failure_falls_back_to_evidence_only():
    llm = FakeLLM({}, fail={"LLMProfile", "LLMInterpretation", "LLMSynthesis"})
    r = await run(llm=llm)
    assert r.mode == "evidence_only"
    assert r.profile.generated_by == "heuristic"
    assert any("language model" in n for n in r.limitations.notes)


@pytest.mark.asyncio
async def test_scores_are_reproducible_and_bounded():
    a, b = await run(), await run()
    assert [(s.key, s.value) for s in a.scores] == [(s.key, s.value) for s in b.scores]
    for s in a.scores:
        assert s.value in (None, 10, 30, 50, 70, 90) and s.method and s.criteria and "Not a probability" in s.disclaimer


def test_heuristic_profile_generates_multiple_queries():
    p = heuristic_profile(IDEA)
    assert len(p.search_queries.web) >= 3
    assert IDEA.title in p.search_queries.web
    assert p.key_features and p.keywords


# ------------------------------------------------------------------ HTTP layer and adapters


@pytest.mark.asyncio
@respx.mock
async def test_retry_then_success():
    route = respx.get("https://api.example/x").mock(side_effect=[httpx.Response(503), httpx.Response(200, json={"ok": 1})])
    async with httpx.AsyncClient() as c:
        assert await request_json(c, "t", "GET", "https://api.example/x", retries=1) == {"ok": 1}
    assert route.call_count == 2


@pytest.mark.asyncio
@respx.mock
async def test_timeout_raises_safe_error():
    respx.get("https://api.example/slow").mock(side_effect=httpx.ReadTimeout("slow"))
    async with httpx.AsyncClient() as c:
        with pytest.raises(UpstreamError) as e:
            await request_json(c, "t", "GET", "https://api.example/slow", retries=0)
    assert "timed out" in e.value.safe_message


@pytest.mark.asyncio
@respx.mock
async def test_github_adapter_parses_api_response():
    respx.get("https://api.github.com/search/repositories").mock(return_value=httpx.Response(200, json={"items": [
        {"full_name": "a/b", "html_url": "https://github.com/a/b", "name": "b", "owner": {"login": "a"}, "description": "d",
         "stargazers_count": 3, "language": "Rust", "pushed_at": "2026-02-02T00:00:00Z"},
        {"full_name": None, "html_url": None}]}))
    async with httpx.AsyncClient() as c:
        out = await GitHubAdapter().search(c, "q", 5)
    assert len(out) == 1 and out[0].metadata["stars"] == 3 and out[0].verification == "verified"


@pytest.mark.asyncio
@respx.mock
async def test_semantic_scholar_adapter_parses_and_rate_limit_is_reported(monkeypatch):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "semantic_scholar_enabled", True)
    monkeypatch.setattr(get_settings(), "semantic_scholar_api_key", "fixture-only")
    respx.get("https://api.semanticscholar.org/graph/v1/paper/search").mock(side_effect=[
        httpx.Response(200, json={"data": [{"paperId": "p1", "title": "T", "year": 2021, "authors": [{"name": "X"}],
                                             "externalIds": {"DOI": "10.1/abc"}, "citationCount": 2, "abstract": "A"}]}),
        httpx.Response(429), httpx.Response(429),
    ])
    async with httpx.AsyncClient() as c:
        out = await SemanticScholarAdapter().search(c, "q", 5)
        assert out[0].url == "https://doi.org/10.1/abc"
        with pytest.raises(UpstreamError) as e:
            await SemanticScholarAdapter().search(c, "q", 5)
    assert e.value.status == 429


@pytest.mark.asyncio
async def test_scores_are_withheld_when_evidence_is_missing():
    ad = adapters(web_available=False, github_error=failing("github", 503))
    for a in ad[2:]:
        a._error = failing(a.provider, 503)
    r = await ResearchPipeline(adapters=ad, llm=LLMClient(), verify_urls=False).run(IDEA)
    by = {s.key: s for s in r.scores}
    for k in ("similarity", "differentiation", "research", "opportunity"):
        assert by[k].value is None and by[k].band == "insufficient"
    assert by["feasibility"].value is not None  # rule-based, needs no retrieval
    assert any(c.label == "UNVERIFIED" and "Not enough evidence" in c.text for c in r.executive_summary)


def test_llm_schema_keeps_fields_named_title():
    from app.llm.client import inline_schema
    from app.llm.prompts import LLMSynthesis
    sch = inline_schema(LLMSynthesis)
    item = sch["properties"]["differentiation"]["items"]
    assert "title" in item["properties"] and "title" in item["required"]
    assert "$ref" not in str(sch)
