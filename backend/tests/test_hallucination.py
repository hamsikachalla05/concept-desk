"""Automated hallucination tests (brief section 8.8).

Each test feeds the system fabricated or unsupported information and checks that it is
flagged, downgraded or dropped instead of being presented as VERIFIED.
"""

import httpx
import pytest
import respx

from app.llm.client import LLMClient
from app.research.adapters.github import verify_repo_url
from app.research.adapters.openalex import OpenAlexAdapter
from app.research.adapters.tavily import TavilyAdapter
from app.research.adapters.url_check import check_url
from app.research.evidence import EvidenceRegistry
from app.research.fakes import FakeLLM
from app.research.pipeline import ResearchPipeline
from app.schemas import Claim

from .factories import IDEA, adapters


def registry_with_source() -> EvidenceRegistry:
    reg = EvidenceRegistry()
    reg.add(type="web", provider="tavily", title="StudyGrid - study planner", url="https://studygrid.example/",
            excerpt="StudyGrid builds a study schedule for university students from exam dates.", verification="reachable")
    return reg


# ------------------------------------------------------------------ fake competitors


def llm_outputs(competitors, papers=None):
    profile = {
        "core_problem": "Students struggle to plan revision", "proposed_solution": "A study schedule planner",
        "target_audience": "university students", "main_functionality": "schedule generation",
        "key_features": ["study schedule", "spaced repetition reminders", "shared planner"],
        "technical_requirements": [], "keywords": ["study", "schedule", "planner", "students"],
        "alternative_terms": ["revision planner"], "competing_categories": ["planner apps"],
        "search_queries": {"web": ["study planner"], "github": ["study planner"], "academic": ["spaced repetition"]},
    }
    claim = {"text": "x", "label": "INFERRED", "source_ids": []}
    synth = {
        "executive_summary": [
            {"text": "The study planner market is worth $4.2 billion and grows 37% a year.", "label": "VERIFIED", "source_ids": ["S1"]},
            {"text": "Zyntrix Labs dominates this category according to https://zyntrix-fake.example/report.", "label": "VERIFIED", "source_ids": ["S77"]},
        ],
        "problem_audience": [claim], "novelty_statement": {"text": "This idea has never been built before.", "label": "VERIFIED", "source_ids": []},
        "feasibility_factors": [], "external_apis": [], "data_dependencies": [], "bottlenecks": [], "security": [],
        "effort_estimate": claim, "stack": [], "gaps": [claim], "differentiation": [],
        "mvp_summary": "See https://made-up-docs.example/mvp for details", "mvp_features": ["a"], "mvp_out_of_scope": [], "mvp_architecture": [],
        "roadmap": [], "risks": [], "final_assessment": [claim],
    }
    return {
        "LLMProfile": profile,
        "LLMInterpretation": {"competitors": competitors, "papers": papers or []},
        "LLMSynthesis": synth,
    }


async def run(llm, **kw):
    pipe = ResearchPipeline(adapters=adapters(**kw), llm=llm, verify_urls=False)
    return await pipe.run(IDEA)


@pytest.mark.asyncio
async def test_fake_competitor_name_not_in_source_is_dropped():
    report = await run(FakeLLM(llm_outputs([
        {"source_id": "S1", "name": "Zyntrix Labs", "kind": "direct", "description": "Zyntrix plans studies.", "features_matched": []},
        {"source_id": "S1", "name": "StudyGrid", "kind": "direct",
         "description": "StudyGrid builds a study schedule for university students from exam dates.", "features_matched": []},
    ])))
    names = [c.name for c in report.competitors]
    assert "Zyntrix Labs" not in names
    assert "StudyGrid" in names
    assert any("Zyntrix Labs" in f.message for f in report.validation)


@pytest.mark.asyncio
async def test_competitor_citing_unretrieved_source_is_dropped():
    report = await run(FakeLLM(llm_outputs([
        {"source_id": "S99", "name": "Ghost App", "kind": "direct", "description": "Does everything.", "features_matched": []},
    ])))
    assert report.competitors == []
    assert any("S99" in f.message for f in report.validation)


@pytest.mark.asyncio
async def test_fabricated_paper_id_is_flagged():
    report = await run(FakeLLM(llm_outputs([], papers=[
        {"source_id": "S404", "relationship": "direct", "explanation": "A landmark 2019 study proves it works."},
    ])))
    assert all(p.source_id != "S404" for p in report.research)
    assert any("S404" in f.message for f in report.validation)


@pytest.mark.asyncio
async def test_unsupported_market_statistics_are_unverified():
    report = await run(FakeLLM(llm_outputs([])))
    stat = next(c for c in report.executive_summary if "$4.2 billion" in c.text)
    assert stat.label == "UNVERIFIED"
    assert "statistic" in (stat.note or "")
    assert any("Unsupported statistic" in f.message for f in report.validation)


@pytest.mark.asyncio
async def test_invented_urls_and_source_ids_are_removed():
    report = await run(FakeLLM(llm_outputs([])))
    zy = next(c for c in report.executive_summary if "Zyntrix" in c.text)
    assert "zyntrix-fake.example" not in zy.text
    assert zy.source_ids == []
    assert zy.label == "UNVERIFIED"
    assert "made-up-docs.example" not in report.mvp.summary


@pytest.mark.asyncio
async def test_originality_claim_without_evidence_is_not_verified():
    report = await run(FakeLLM(llm_outputs([])))
    assert report.novelty.statement.label != "VERIFIED"


# ------------------------------------------------------------------ claim validator unit tests


def test_verified_claim_without_sources_is_downgraded():
    reg = registry_with_source()
    c = reg.validate_claim(Claim(text="StudyGrid is used by every student.", label="VERIFIED"))
    assert c.label == "UNVERIFIED"


def test_verified_claim_with_unrelated_source_is_downgraded():
    reg = registry_with_source()
    c = reg.validate_claim(Claim(text="Quantum blockchain wearables reduce carbon emissions.", label="VERIFIED", source_ids=["S1"]))
    assert c.label == "UNVERIFIED"
    assert "does not appear to support" in c.note


def test_supported_claim_stays_verified():
    reg = registry_with_source()
    c = reg.validate_claim(Claim(text="StudyGrid builds a study schedule for university students.", label="VERIFIED", source_ids=["S1"]))
    assert c.label == "VERIFIED"


def test_not_found_never_carries_citations():
    reg = registry_with_source()
    c = reg.validate_claim(Claim(text="No close matches were identified.", label="NOT_FOUND", source_ids=["S1"]))
    assert c.source_ids == []


def test_statistic_present_in_source_is_allowed():
    reg = EvidenceRegistry()
    reg.add(type="web", provider="tavily", title="Report", url="https://r.example/",
            excerpt="Survey: 40% of students use a planner app daily.", verification="reachable")
    c = reg.validate_claim(Claim(text="40% of students use a planner app daily.", label="VERIFIED", source_ids=["S1"]))
    assert c.label == "VERIFIED"


def test_claim_relying_on_broken_link_is_unverified():
    reg = EvidenceRegistry()
    reg.add(type="web", provider="tavily", title="StudyGrid planner", url="https://dead.example/",
            excerpt="StudyGrid builds a study schedule for students.", verification="unreachable")
    c = reg.validate_claim(Claim(text="StudyGrid builds a study schedule for students.", label="VERIFIED", source_ids=["S1"]))
    assert c.label == "UNVERIFIED"


def test_duplicate_paper_from_two_indexes_is_cross_verified():
    reg = EvidenceRegistry()
    a = reg.add(type="paper", provider="openalex", title="P", url="https://doi.org/10.5555/x", metadata={"doi": "10.5555/x"})
    b = reg.add(type="paper", provider="semantic_scholar", title="P", url="https://doi.org/10.5555/X", metadata={"doi": "10.5555/X"})
    assert a.id == b.id
    assert a.metadata["cross_verified"] is True


# ------------------------------------------------------------------ invalid GitHub URLs / broken links / missing metadata


@pytest.mark.asyncio
@respx.mock
async def test_invalid_github_repository_url_is_rejected():
    respx.get("https://api.github.com/repos/nobody/does-not-exist").mock(return_value=httpx.Response(404, json={"message": "Not Found"}))
    async with httpx.AsyncClient() as client:
        assert await verify_repo_url(client, "https://github.com/nobody/does-not-exist") is None
        assert await verify_repo_url(client, "https://github.com/not a repo") is None
        assert await verify_repo_url(client, "https://gitlab.com/a/b") is None


@pytest.mark.asyncio
@respx.mock
async def test_real_github_repository_url_is_verified():
    respx.get("https://api.github.com/repos/acme/tool").mock(return_value=httpx.Response(200, json={
        "full_name": "acme/tool", "html_url": "https://github.com/acme/tool", "name": "tool", "owner": {"login": "acme"},
        "description": "A tool", "stargazers_count": 5, "language": "Go", "pushed_at": "2026-01-01T00:00:00Z"}))
    async with httpx.AsyncClient() as client:
        r = await verify_repo_url(client, "https://github.com/acme/tool")
    assert r and r.metadata["stars"] == 5 and r.verification == "verified"


@pytest.mark.asyncio
@respx.mock
async def test_broken_source_link_is_marked_unreachable():
    respx.head("https://broken.example/page").mock(return_value=httpx.Response(404))
    respx.head("https://down.example/").mock(side_effect=httpx.ConnectError("refused"))
    respx.head("https://ok.example/").mock(return_value=httpx.Response(200))
    async with httpx.AsyncClient() as client:
        assert (await check_url(client, "https://broken.example/page"))[0] == "unreachable"
        assert (await check_url(client, "https://down.example/"))[0] == "unreachable"
        assert (await check_url(client, "https://ok.example/"))[0] == "reachable"
        assert (await check_url(client, "javascript:alert(1)"))[0] == "failed"


@pytest.mark.asyncio
@respx.mock
async def test_results_with_missing_metadata_are_not_evidence(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    respx.post("https://api.tavily.com/search").mock(return_value=httpx.Response(200, json={"results": [
        {"title": "No URL here", "content": "x"},
        {"url": "https://no-title.example/", "content": "x"},
        {"title": "Good", "url": "https://good.example/", "content": "fine"},
    ]}))
    respx.get("https://api.openalex.org/works").mock(return_value=httpx.Response(200, json={"results": [
        {"id": "https://openalex.org/W1", "display_name": None, "doi": None},
        {"id": None, "display_name": "Untitled locator", "doi": None, "primary_location": None},
        {"id": "https://openalex.org/W3", "display_name": "Real paper", "doi": "https://doi.org/10.5555/r",
         "publication_year": 2020, "authorships": [], "abstract_inverted_index": {"hello": [0], "world": [1]}},
    ]}))
    async with httpx.AsyncClient() as client:
        web = await TavilyAdapter().search(client, "q", 5)
        papers = await OpenAlexAdapter().search(client, "q", 5)
    assert [r.title for r in web] == ["Good"]
    assert [p.title for p in papers] == ["Real paper"]
    assert papers[0].excerpt == "hello world"


@pytest.mark.asyncio
async def test_no_llm_report_has_no_unsupported_verified_claims():
    """Evidence-only mode: every VERIFIED claim cites a registered source."""
    report = await ResearchPipeline(adapters=adapters(), llm=LLMClient(), verify_urls=False).run(IDEA)
    ids = {s.id for s in report.sources}
    claims = report.executive_summary + report.problem_audience + report.gaps + report.final_assessment
    for c in claims:
        if c.label == "VERIFIED":
            assert c.source_ids and set(c.source_ids) <= ids
