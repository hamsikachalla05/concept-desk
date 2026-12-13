"""Disabled providers do no work and cannot change research completeness."""
import httpx
import pytest

from app.config import get_settings
from app.http import make_client
from app.research.adapters.semantic_scholar import SemanticScholarAdapter, API
from app.research.pipeline import ResearchPipeline
from app.research.quality import describe
from app.research.understanding import heuristic_profile
from .factories import IDEA


@pytest.mark.parametrize("enabled,key", [(False, None), (False, "fixture-only"), (True, None),
                                         (True, "  "), (True, "token with spaces"), (True, "placeholder")])
async def test_disabled_does_not_schedule_or_use_transport(monkeypatch, enabled, key):
    settings = get_settings()
    monkeypatch.setattr(settings, "semantic_scholar_enabled", enabled)
    monkeypatch.setattr(settings, "semantic_scholar_api_key", key)
    adapter = SemanticScholarAdapter()
    assert not adapter.availability()[0]
    pipe = ResearchPipeline(adapters=[adapter])
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda req: pytest.fail("network"))) as client:
        assert not await adapter.search(client, "query", 1)
        async def forbidden(*args):
            pytest.fail("disabled provider was scheduled")
        monkeypatch.setattr(pipe, "_search_within_limit", forbidden)
        status, = await pipe._search_all(client, heuristic_profile(IDEA), set())
    assert not status.available and status.reason
    assert not status.queries_failed and not status.queries_ok and not pipe.searches
    assert describe("live", {"S1"}, {"S1"}, [], [], [])[0].status == "fully_ai"


async def test_enabled_auth_header_and_no_anonymous_fallback(monkeypatch):
    from app.http import UpstreamError
    settings = get_settings()
    monkeypatch.setattr(settings, "semantic_scholar_enabled", True)
    monkeypatch.setattr(settings, "semantic_scholar_api_key", " fixture-only ")
    adapter = SemanticScholarAdapter()
    assert adapter.availability() == (True, None)
    calls = []
    def respond(request):
        assert request.headers["x-api-key"] == "fixture-only"
        calls.append(request.url.host)
        return httpx.Response(401)
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        with pytest.raises(UpstreamError) as error:
            await adapter.search(client, "query", 1)
    assert error.value.status == 401 and calls == ["api.semanticscholar.org"]


async def test_disabled_policy_covers_incidental_links():
    assert not get_settings().semantic_scholar_enabled
    async with make_client() as client:
        for url in (API, "https://www.semanticscholar.org/paper/example"):
            request = client.build_request("GET", url)
            with pytest.raises(httpx.UnsupportedProtocol):
                for check in client.event_hooks["request"]:
                    await check(request)



async def test_disabled_index_has_same_quality_as_openalex_alone(monkeypatch):
    from .test_qualitative import DATA, _adapters
    from app.research.fakes import FakeLLM
    from app.schemas import IdeaIn

    monkeypatch.setattr(get_settings(), "evaluation_engine", "qualitative")
    monkeypatch.setattr("app.research.pipeline.refine", lambda idea, profile: None)
    d = DATA["concept"]

    async def run(extra):
        adapters = [a for a in _adapters(d) if a.provider != "semantic_scholar"]
        pipe = ResearchPipeline(adapters=adapters + extra, llm=FakeLLM(
            {k: v for k, v in d["model"].items() if v}), verify_urls=False)
        return await pipe.run(IdeaIn(**d["idea"]))

    baseline = await run([])
    result = await run([SemanticScholarAdapter()])
    assert result.quality == baseline.quality
    assert "search provider coverage" not in result.quality.missing
    assert [s.id for s in result.sources] == [s.id for s in baseline.sources]
    assert not any(s.provider == "semantic_scholar" for s in result.limitations.searches)
    assert any("Semantic Scholar: not searched" in n for n in result.limitations.notes)
    assert any(p.provider == "openalex" and p.queries_ok for p in result.limitations.providers)


async def test_disabled_link_check_is_not_reported_as_unreachable():
    from app.research.adapters.url_check import check_url
    async with make_client() as client:
        status, note = await check_url(client, "https://www.semanticscholar.org/paper/example")
    assert status == "unchecked" and "switched off" in note


def test_historical_report_with_semantic_scholar_sources_still_renders():
    """Reports saved while Semantic Scholar was searched keep and show those sources, whatever the setting now."""
    import json
    from pathlib import Path
    from app.report.notices import with_notices
    from app.report.pdf import render_pdf
    from app.schemas import Report
    data = json.loads((Path(__file__).resolve().parents[1] / "app" / "assets" / "demo-report.json").read_text(encoding="utf-8"))
    paper = next(s for s in data["sources"] if s["type"] == "paper")
    paper["provider"] = "semantic_scholar"
    data["limitations"]["providers"].append({**data["limitations"]["providers"][-1], "provider": "semantic_scholar",
                                             "label": "Semantic Scholar", "available": True, "queries_ok": 2, "results": 3})
    report = with_notices(Report.model_validate(data))
    assert any(s.provider == "semantic_scholar" for s in report.sources)
    assert render_pdf(report)[:4] == b"%PDF"
