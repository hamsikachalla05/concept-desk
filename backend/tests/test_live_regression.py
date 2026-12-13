"""Regression tests for the zero-source report of 9 Dec 2026.

That run kept no sources: Tavily, GitHub and Semantic Scholar timed out (this machine had
no working IPv4 route, and Avast HTTPS scanning was intercepting TLS), and OpenAlex
returned 18 papers that the paper filter discarded. The report was still shown as a
completed analysis. These tests cover the real adapters against mocked HTTP responses.
"""

import ssl
import time

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.db import init_db, reset_engine
from app.http import UpstreamError, make_client, request_json, sanitize
from app.llm.client import LLMClient
from app.research.adapters.base import RawResult
from app.research.adapters.github import GitHubAdapter
from app.research.adapters.openalex import OpenAlexAdapter
from app.research.adapters.semantic_scholar import SemanticScholarAdapter
from app.research.adapters.tavily import TavilyAdapter
from app.research.fakes import FakeAdapter
from app.research.pipeline import ResearchPipeline, research_failure
from app.research.text import core_terms, relevance
from app.schemas import IdeaIn

CONCEPT = IdeaIn(
    title="Concept Desk — AI-Powered Idea Validation Platform",
    description="Concept Desk is an AI-powered research and idea validation platform that helps students, developers, "
                "researchers and startup founders investigate ideas before building them. Users submit an idea and the "
                "platform searches existing products, competitors, GitHub repositories and academic research to produce "
                "an evidence-backed report with competitor discovery, technical feasibility assessment and prior art search.",
    category="ai_ml",
)

TAVILY = "https://api.tavily.com/search"
GITHUB = "https://api.github.com/search/repositories"
OPENALEX = "https://api.openalex.org/works"
S2 = "https://api.semanticscholar.org/graph/v1/paper/search"

TAVILY_OK = {"results": [
    {"title": "ValidatorAI - validate your startup idea", "url": "https://validatorai.example/",
     "content": "ValidatorAI validates startup ideas with competitor analysis, market research and feasibility feedback.", "score": 0.9},
    {"title": "IdeaProof: AI idea validation and competitor discovery", "url": "https://ideaproof.example/",
     "content": "IdeaProof is an idea validation tool: competitor discovery, market research reports and an MVP roadmap.", "score": 0.8},
]}
GITHUB_OK = {"items": [
    {"full_name": "acme/idea-validator", "html_url": "https://github.com/acme/idea-validator", "name": "idea-validator",
     "owner": {"login": "acme"}, "description": "Startup idea validation with competitor discovery and market research",
     "stargazers_count": 120, "language": "Python", "pushed_at": "2026-10-01T00:00:00Z", "topics": ["idea-validation", "startup"]},
]}
OPENALEX_OK = {"results": [
    {"id": "https://openalex.org/W1", "display_name": "Towards Computational Assessment of Idea Novelty",
     "doi": "https://doi.org/10.5555/novelty", "publication_year": 2019, "cited_by_count": 40,
     "abstract_inverted_index": {"We": [0], "propose": [1], "a": [2], "computational": [3], "assessment": [4], "of": [5],
                                 "idea": [6], "novelty": [7], "for": [8], "evaluating": [9], "new": [10], "ideas": [11]},
     "authorships": [{"author": {"display_name": "A. Author"}}], "primary_location": {"source": {"display_name": "Venue"}}},
    {"id": "https://openalex.org/W2", "display_name": "Microwave-Assisted Organic Synthesis",
     "doi": "https://doi.org/10.5555/microwave", "publication_year": 2005,
     "abstract_inverted_index": {"Microwave": [0], "heating": [1], "accelerates": [2], "organic": [3], "synthesis": [4]}},
]}
S2_OK = {"data": [
    {"paperId": "p1", "title": "On the Limits of LLM-as-Judge for Scientific Novelty Assessment", "year": 2025,
     "abstract": "We study automated novelty assessment and evaluation of research ideas with language models, compared "
                 "with expert idea evaluation and technical feasibility assessment.",
     "externalIds": {"DOI": "10.5555/judge"}, "authors": [{"name": "B. Author"}], "citationCount": 3},
]}


def real_adapters():
    return [TavilyAdapter(), GitHubAdapter(), OpenAlexAdapter(), SemanticScholarAdapter()]


@pytest.fixture
def keys(monkeypatch):
    monkeypatch.setenv("SEMANTIC_SCHOLAR_ENABLED", "true")
    monkeypatch.setenv("SEMANTIC_SCHOLAR_API_KEY", "fixture-only")
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test-secret-0123456789")
    monkeypatch.setenv("HTTP_MAX_RETRIES", "1")
    from app.config import get_settings
    get_settings.cache_clear()


def failing_run_profile(idea):
    """The keywords, features and queries the model planned in the failing 9 Dec run."""
    from app.research.understanding import heuristic_profile
    p = heuristic_profile(idea)
    p.keywords = ["idea validation", "competitor discovery", "technical feasibility", "prior art research", "academic search",
                  "MVP roadmap", "evidence-backed analysis"]
    p.key_features = ["Automated competitor discovery", "Academic research integration", "Code repository search",
                      "Technical feasibility assessment", "Source-backed report generation", "Actionable MVP roadmap"]
    p.search_queries.web = [idea.title, "automated idea validation tool", "AI startup competitor research platform",
                            "prior art and competitor search engine"]
    p.search_queries.github = ["idea validation platform", "competitor research tool", "prior art search engine"]
    p.search_queries.academic = ["automated prior art identification software concepts", "AI based competitive intelligence analysis",
                                 "novelty evaluation and technical feasibility assessment"]
    return p


@pytest.fixture
def planned(monkeypatch):
    from app.research import pipeline

    async def fake_build_profile(idea, llm):
        return failing_run_profile(idea), None
    monkeypatch.setattr(pipeline, "build_profile", fake_build_profile)


# ------------------------------------------------------------------ successful retrieval


@pytest.mark.asyncio
@respx.mock
async def test_successful_retrieval_keeps_sources_from_every_provider(keys, planned):
    respx.post(TAVILY).mock(return_value=httpx.Response(200, json=TAVILY_OK))
    respx.get(GITHUB).mock(return_value=httpx.Response(200, json=GITHUB_OK))
    respx.get(OPENALEX).mock(return_value=httpx.Response(200, json=OPENALEX_OK))
    respx.get(S2).mock(return_value=httpx.Response(200, json=S2_OK))
    async with httpx.AsyncClient() as c:
        r = await ResearchPipeline(adapters=real_adapters(), llm=LLMClient(), http=c, verify_urls=False).run(CONCEPT)
    by = {p.provider: p for p in r.limitations.providers}
    assert all(p.queries_failed == 0 and p.queries_ok > 0 for p in by.values())
    assert {s.provider for s in r.sources} == {"tavily", "github", "openalex", "semantic_scholar"}
    assert r.open_source and r.research
    titles = [p.title for p in r.research]
    assert any("Idea Novelty" in t for t in titles)
    assert not any("Microwave" in t for t in titles)  # off-topic paper still filtered
    assert research_failure(r) is None
    # every source came from a mocked API response: nothing invented
    assert all(s.url.startswith(("https://validatorai", "https://ideaproof", "https://github.com/acme", "https://doi.org/10.5555"))
               for s in r.sources)


# ------------------------------------------------------------------ partial failures


@pytest.mark.asyncio
@respx.mock
async def test_partial_failure_records_reasons_and_keeps_the_rest(keys, planned):
    respx.post(TAVILY).mock(return_value=httpx.Response(200, json=TAVILY_OK))
    gh = respx.get(GITHUB).mock(side_effect=httpx.ConnectTimeout("timed out"))
    respx.get(OPENALEX).mock(return_value=httpx.Response(200, json=OPENALEX_OK))
    respx.get(S2).mock(return_value=httpx.Response(403, json={"message": "Forbidden: invalid key tvly-test-secret-0123456789"}))
    async with httpx.AsyncClient() as c:
        r = await ResearchPipeline(adapters=real_adapters(), llm=LLMClient(), http=c, verify_urls=False).run(CONCEPT)

    by = {p.provider: p for p in r.limitations.providers}
    assert by["tavily"].queries_ok and by["openalex"].queries_ok and r.sources
    # GitHub: unreachable twice in a row (each attempt retried once), then the rest is skipped
    assert by["github"].queries_failed == 2 and gh.call_count == 4
    gh_records = [s for s in r.limitations.searches if s.provider == "github"]
    assert [s.status for s in gh_records].count("skipped") == len(gh_records) - 2
    assert "connection timed out" in by["github"].last_error
    # Semantic Scholar: the HTTP status and the API's message are reported, with the key removed
    assert by["semantic_scholar"].queries_failed == 1
    assert "HTTP 403" in by["semantic_scholar"].last_error and "Forbidden" in by["semantic_scholar"].last_error
    assert "tvly-test-secret" not in by["semantic_scholar"].last_error
    assert any("GitHub" in n and "connection timed out" in n for n in r.limitations.notes)
    assert research_failure(r) is None


@pytest.mark.asyncio
@respx.mock
async def test_rate_limit_is_retried_with_retry_after_then_succeeds(keys):
    route = respx.get(S2).mock(side_effect=[httpx.Response(429, headers={"Retry-After": "0"}), httpx.Response(200, json=S2_OK)])
    async with httpx.AsyncClient() as c:
        out = await SemanticScholarAdapter().search(c, "idea novelty", 5)
    assert route.call_count == 2 and out


@pytest.mark.asyncio
@respx.mock
async def test_tls_certificate_failure_is_named_and_not_retried():
    route = respx.get("https://api.example/x").mock(
        side_effect=httpx.ConnectError("[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: unable to get local issuer certificate"))
    async with httpx.AsyncClient() as c:
        with pytest.raises(UpstreamError) as e:
            await request_json(c, "t", "GET", "https://api.example/x", retries=2)
    assert route.call_count == 1
    assert e.value.kind == "tls" and "certificate" in e.value.safe_message


@pytest.mark.asyncio
@respx.mock
async def test_http_error_message_carries_status_and_sanitized_body(keys):
    respx.get("https://api.example/x").mock(return_value=httpx.Response(
        400, json={"error": "bad request for api_key=abcdef123456 and Bearer tvly-test-secret-0123456789"}))
    async with httpx.AsyncClient() as c:
        with pytest.raises(UpstreamError) as e:
            await request_json(c, "t", "GET", "https://api.example/x", retries=0)
    msg = e.value.safe_message
    assert e.value.status == 400 and "HTTP 400" in msg and "bad request" in msg
    assert "abcdef123456" not in msg and "tvly-test-secret" not in msg


def test_sanitize_removes_configured_keys_and_token_shapes(keys):
    text = "auth Bearer tvly-test-secret-0123456789 url ?api_key=zzz999yyy&mailto=me@example.com ghp_abcdefghijklmnop1234"
    out = sanitize(text)
    for leaked in ("tvly-test-secret", "zzz999yyy", "me@example.com", "ghp_abcdefghijklmnop1234"):
        assert leaked not in out


def test_client_verifies_certificates_with_os_store():
    client = make_client()
    try:
        assert isinstance(client._transport._pool._ssl_context, ssl.SSLContext)  # type: ignore[attr-defined]
        assert client._transport._pool._ssl_context.verify_mode == ssl.CERT_REQUIRED  # type: ignore[attr-defined]
    finally:
        import asyncio
        asyncio.run(client.aclose())


# ------------------------------------------------------------------ relevance filtering


def test_word_families_and_hyphenated_compounds_match():
    assert core_terms("competitive intelligence") & core_terms("competitor discovery")
    assert core_terms("evidence-backed report") >= {"evidence"}
    assert "idea" in core_terms("Towards computational assessment of idea novelty")


def test_looser_relevance_matching_does_not_loosen_evidence_checks():
    from app.research.text import phrase_supported, stem, stem_set
    assert stem("validator") != stem("validation") and stem("competitor") != stem("competitive")
    assert not stem_set("competitive validator") & stem_set("competitor validation")
    assert not phrase_supported("idea validator", "validation of plans")


@pytest.mark.asyncio
async def test_on_topic_papers_from_the_failing_run_are_kept_and_off_topic_dropped():
    """Titles from the OpenAlex results the 9 Dec run discarded (abstracts shortened)."""
    papers = [
        RawResult("Towards Computational Assessment of Idea Novelty", "https://doi.org/10.5555/a",
                  "Computational assessment of the novelty of ideas, evaluating new idea proposals.", {"year": 2019}),
        RawResult("Design creativity: refined method for novelty assessment", "https://doi.org/10.5555/b",
                  "A refined method for novelty assessment and evaluation of design ideas.", {"year": 2015}),
        RawResult("Microwave-Assisted Organic Synthesis", "https://doi.org/10.5555/c",
                  "Microwave heating accelerates organic chemical synthesis.", {"year": 2005}),
        RawResult("Automated structure discovery in atomic force microscopy", "https://doi.org/10.5555/d",
                  "Deep learning recovers molecular structure from atomic force microscopy images.", {"year": 2020}),
    ]
    prof = failing_run_profile(CONCEPT)
    prof.search_queries.academic = ["novelty evaluation and technical feasibility assessment"]
    ad = [FakeAdapter("tavily", "web", []), FakeAdapter("github", "github", []),
          FakeAdapter("openalex", "paper", papers), FakeAdapter("semantic_scholar", "paper", [])]
    pipe = ResearchPipeline(adapters=ad, llm=LLMClient(), verify_urls=False)
    terms = pipe._profile_terms(CONCEPT, prof)
    await pipe._search_provider(None, ad[2], _status(), prof.search_queries.academic, 6, terms)  # type: ignore[arg-type]
    kept = {s.title for s in pipe.registry.of_type("paper")}
    assert "Towards Computational Assessment of Idea Novelty" in kept
    assert "Design creativity: refined method for novelty assessment" in kept
    assert "Microwave-Assisted Organic Synthesis" not in kept
    assert "Automated structure discovery in atomic force microscopy" not in kept


def _status():
    from app.schemas import ProviderStatus
    return ProviderStatus(provider="openalex", label="OpenAlex", available=True)


def test_relevance_ignores_generic_words():
    assert relevance(core_terms("idea validation competitor discovery"), "AI technology platform software tool") == 0


# ------------------------------------------------------------------ zero-source runs


def _all_failing():
    err = UpstreamError("x", "connection timed out (the host could not be reached from this network)", kind="timeout")
    out = []
    for p, t in (("tavily", "web"), ("github", "github"), ("openalex", "paper"), ("semantic_scholar", "paper")):
        e = UpstreamError(p, err.safe_message, kind="timeout")
        out.append(FakeAdapter(p, t, error=e, label=p))
    return out


@pytest.mark.asyncio
async def test_zero_source_run_is_flagged_as_failure():
    r = await ResearchPipeline(adapters=_all_failing(), llm=LLMClient(), verify_urls=False).run(CONCEPT)
    assert r.sources == []
    msg = research_failure(r)
    assert msg and "No sources could be retrieved" in msg
    assert "tavily: 0 of" in msg and "connection timed out" in msg


@pytest.mark.asyncio
async def test_zero_results_kept_after_filtering_is_also_a_failure():
    junk = [RawResult("Microwave-Assisted Organic Synthesis", "https://doi.org/10.5555/c", "Microwave heating of organic synthesis.")]
    ad = [FakeAdapter("tavily", "web", []), FakeAdapter("github", "github", []),
          FakeAdapter("openalex", "paper", junk, label="OpenAlex"), FakeAdapter("semantic_scholar", "paper", [])]
    r = await ResearchPipeline(adapters=ad, llm=LLMClient(), verify_urls=False).run(CONCEPT)
    msg = research_failure(r)
    assert msg and "none relevant enough to keep" in msg
    assert any("none was relevant enough" in n for n in r.limitations.notes)


def test_api_marks_zero_source_analysis_failed_without_report(monkeypatch):
    reset_engine()
    from app import main
    from app.routers import analyses

    init_db()
    analyses._limiter = None
    monkeypatch.setattr(analyses, "pipeline_factory",
                        lambda progress=None: ResearchPipeline(adapters=_all_failing(), llm=LLMClient(), verify_urls=False, progress=progress))
    desk = {"Cookie": "cd_session=5c9e07b4d1824f6ab3e870d4a1c9f2655c9e07b4d18"}
    with TestClient(main.app) as c:
        aid = c.post("/api/analyses", json={"title": CONCEPT.title, "description": CONCEPT.description, "category": "ai_ml"},
                     headers=desk).json()["id"]
        for _ in range(100):
            done = c.get(f"/api/analyses/{aid}", headers=desk).json()
            if done["status"] in ("completed", "failed"):
                break
            time.sleep(0.05)
        assert done["status"] == "failed" and done["report"] is None
        assert "No sources could be retrieved" in done["error"]
        assert c.get(f"/api/analyses/{aid}/pdf", headers=desk).status_code == 409
