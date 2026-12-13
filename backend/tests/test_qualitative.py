"""Qualitative sections instead of scores (methodology q1).

Offline replays of the five ideas from the live runs of 13 Dec 2026: the recorded searches, the recorded
understand and interpret answers, and the recorded answer of the new synthesis prompt. Plus unit tests of the
checks every section passes before it reaches a report.
"""

from __future__ import annotations

import gzip
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.config import get_settings
from app.http import UpstreamError
from app.research import sections as sec
from app.research.adapters.base import Adapter, RawResult
from app.research.fakes import FakeLLM
from app.research.pipeline import ResearchPipeline
from app.schemas import METHODOLOGY_Q, IdeaIn, Report, SolutionComparison, Source

DATA = json.loads(gzip.decompress((Path(__file__).parent / "fixtures" / "live_before_20261213.json.gz").read_bytes()))
KEYS = sorted(DATA)


class Replay(Adapter):
    def __init__(self, provider, source_type, searches, refused):
        self.provider, self.label, self.source_type, self._searches, self._refused = provider, provider, source_type, searches, refused

    async def search(self, client, query, limit):
        if query in self._refused:
            raise UpstreamError(self.provider, "failed in the recorded run", status=429)
        return [RawResult(r["title"], r["url"], r["excerpt"], dict(r["metadata"]), r["verification"]) for r in self._searches.get(query, [])][:limit]


def _adapters(d):
    refused: dict[str, set] = {}
    for p, q, _ in d["failed_searches"]:
        refused.setdefault(p, set()).add(q)
    return [Replay(p, t, d["search"].get(p, {}), refused.get(p, set())) for p, t in
            (("tavily", "web"), ("github", "github"), ("openalex", "paper"), ("semantic_scholar", "paper"))]


_cache: dict[tuple[str, str], Report] = {}


async def replay(key: str, engine: str, monkeypatch, fail: set[str] | None = None) -> Report:
    monkeypatch.setenv("EVALUATION_ENGINE", engine)
    get_settings.cache_clear()
    tag = (key, engine + ("-fail" if fail else ""))
    if tag not in _cache:
        d = DATA[key]
        # IDs in recorded model answers refer to the original query order and original
        # input terms. Freeze the plan here. Exercise live planning in test_phase_c.
        monkeypatch.setattr("app.research.pipeline.refine", lambda idea, profile: None)
        _cache[tag] = await ResearchPipeline(adapters=_adapters(d), llm=FakeLLM({k: v for k, v in d["model"].items() if v}, fail=fail),
                                             verify_urls=False).run(IdeaIn(**d["idea"]))
    return _cache[tag]


@pytest.fixture(params=KEYS)
def key(request):
    return request.param


async def test_reports_have_five_checked_sections_and_no_scores(key, monkeypatch):
    r = await replay(key, "qualitative", monkeypatch)
    assert r.methodology == METHODOLOGY_Q and r.mode == "live" and r.scores == []
    assert [s.key for s in r.sections] == ["originality", "existing_work", "differentiation", "feasibility", "potential"]
    ids = {s.id for s in r.sources}
    for s in r.sections:
        assert s.written_by == "model" and len(s.assessment.split()) >= 20, (s.key, s.assessment)
        assert s.recommendations and s.limitations
        for e in s.evidence:
            assert e.source_id in ids  # no invented sources
            assert not e.quote or e.quote_checked  # a quote is shown only if it is in the source's own text
        text = " ".join([s.assessment, *s.limitations, *s.recommendations, s.proposed or ""])
        assert not sec.OVERCLAIM_RE.search(text) or re.search(r"\b(not|cannot|no evidence)\b", text)
        assert not sec.GRADE_RE.search(text)
        assert all(i in ids for i in re.findall(r"\bS\d+\b", text))
    orig = r.sections[0]
    assert orig.proposed and orig.demonstrated
    expected = {"research": "Research potential", "social_impact": "Social potential"}.get(DATA[key]["idea"]["category"], "Commercial potential")
    assert r.sections[-1].title == expected


async def test_retrieval_provenance_and_closest_match(key, monkeypatch):
    """Phase C can reject irrelevant evidence. Never reuse an ID or compare a dropped solution."""
    old = await replay(key, "v2", monkeypatch)
    new = await replay(key, "qualitative", monkeypatch)
    original = {s.id: s.url for s in old.sources}
    retained = {s.id: s.url for s in new.sources}
    assert all(original[i] == retained[i] for i in retained.keys() & original.keys())
    assert {p.source_id for p in new.research} <= retained.keys()
    assert {repo.source_id for repo in new.open_source} <= retained.keys()
    assert all(retained[c.source_ids[0]] == c.url for c in new.competitors)
    comparisons = {x.source_id for x in new.evaluation.comparisons}
    assert comparisons <= retained.keys()
    if new.evaluation.closest_match:
        assert new.evaluation.closest_match in comparisons
    assert len(new.sections) == 5
    for field in ("gaps", "differentiation", "risks"):
        assert getattr(new, field), field  # the rest of the synthesis is still written


async def test_without_a_model_the_sections_say_so(monkeypatch):
    r = await replay("gcace", "qualitative", monkeypatch, fail={"LLMSynthesisQ"})
    assert len(r.sections) == 5 and all(s.written_by == "evidence" for s in r.sections)
    assert all(any("without a language model" in x for x in s.limitations) for s in r.sections)
    assert r.scores == []


# ------------------------------------------------------------------ the checks


def _ck(**kw):
    sources = {f"S{i}": Source(id=f"S{i}", type="paper" if i > 5 else "web", title=f"Source {i}", url=f"https://e.org/{i}", provider="x",
                      retrieved_at=datetime.now(timezone.utc))
               for i in range(1, 9)}
    base = dict(sources=sources, allowed=set(sources), comparisons=[], competitor_kind={"S1": "direct", "S2": "adjacent"},
                paper_relationship={"S6": "background"}, quote_found=lambda q, sid: q == "exact words here",
                contradicted=lambda t: sources["S3"] if "no tool" in t else None,
                searches_worked={"web": 1.0, "papers": 0.5}, failed_searches=[], lens="commercial", kind="software")
    base.update(kw)
    return sec.Checks(**base)


def test_roles_follow_the_evidence_not_the_models_word():
    ck = _ck(comparisons=[SolutionComparison(source_id="S6", name="p", type="paper", overlap={"problem": 1, "methodology": 3, "contribution": 1}),
                          SolutionComparison(source_id="S2", name="q", type="product", overlap={"problem": 1, "contribution": 0, "capability": 0})])
    assert sec.role_for("S1", "direct competitor", ck) == ("direct competitor", None)
    role, note = sec.role_for("S2", "direct competitor", ck)  # an adjacent product sharing nothing
    assert role == "background" and note
    assert sec.role_for("S6", "direct competitor", ck)[0] == "transferable research"  # one shared method, another problem
    assert sec.role_for("S6", "partial overlap", ck)[0] == "transferable research"


def test_text_checks_remove_overclaims_grades_lacks_unknown_ids_and_contradicted_absence():
    ck = _ck(allowed={"S1", "S2", "S3"})
    raw = {"originality": {"assessment": "This is a novel, first-of-its-kind tool. It combines A and B (S1). Feasibility is high. "
                                         "There is no tool that does this. Competitor X offers dashboards (S2), but lacks exports. See S9.",
                           "evidence": [{"source_id": "S1", "role": "direct competitor", "shows": "does the job", "quote": "exact words here"},
                                        {"source_id": "S9", "role": "background", "shows": "?", "quote": ""},
                                        {"source_id": "S2", "role": "partial overlap", "shows": "dashboards", "quote": "invented quote"}],
                           "limitations": ["Searches were small."], "recommendations": ["Interview five users."],
                           "proposed": "A and B together.", "demonstrated": ""}}
    out = sec.from_model(raw, ck)[0]
    assert out.assessment == "It combines A and B (S1). Competitor X offers dashboards (S2). See."
    assert [e.source_id for e in out.evidence] == ["S1", "S2"]
    assert out.evidence[0].quote_checked and out.evidence[1].quote == "" and not out.evidence[1].quote_checked
    assert out.demonstrated.startswith("Nothing demonstrated")
    assert any("paper searches 50% worked" in x and "not confirmed absence" in x for x in out.limitations)
    assert len(ck.removed) >= 5


def test_the_judges_own_scores_are_not_mistaken_for_a_rating():
    ck = _ck()
    t = sec._clean_text("The detector must handle noisy LLM judge scores and calibrating human ratings.", ck, "x")
    assert t.startswith("The detector") and not ck.removed
