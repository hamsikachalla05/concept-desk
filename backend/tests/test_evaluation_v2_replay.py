"""The five recorded reports replayed through Evaluation Engine V2, offline.

Searches are the recorded ones (the semantic_scholar refusals are replayed as refusals). The V2
model fields come from tests/v2_standins.py, written by hand; their contribution queries are left
out so the replay asks exactly the recorded searches. Run with -s to print the per-fixture table.
"""

import gzip
import json
from pathlib import Path

import pytest

from app.config import get_settings
from app.http import UpstreamError
from app.research import integrity as ig
from app.research.adapters.base import Adapter, RawResult
from app.research.fakes import FakeLLM
from app.research.pipeline import ResearchPipeline
from app.schemas import METHODOLOGY_V2, IdeaIn, Report

from .v2_standins import v2_model

DATA = json.loads(gzip.decompress((Path(__file__).parent / "fixtures" / "five_reports_20261212.json.gz").read_bytes()))
KEYS = sorted(DATA)


class Replay(Adapter):
    def __init__(self, provider, source_type, searches, refused):
        self.provider, self.label, self.source_type, self._searches, self._refused = provider, provider, source_type, searches, refused

    async def search(self, client, query, limit):
        if query in self._refused:
            raise UpstreamError(self.provider, "rate limited (HTTP 429) after 3 attempts", status=429)
        return [RawResult(r["title"], r["url"], r["excerpt"], dict(r["metadata"]), r["verification"])
                for r in self._searches.get(query, [])][:limit]


_cache: dict[str, Report] = {}


@pytest.fixture
def v2(monkeypatch):
    monkeypatch.setenv("EVALUATION_ENGINE", "v2")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


async def replay(key: str) -> Report:
    if key not in _cache:
        d = DATA[key]
        refused = {q for p, q, _ in d.get("failed_searches", []) if p == "semantic_scholar"}
        ads = [Replay("tavily", "web", d["search"].get("tavily", {}), set()), Replay("github", "github", d["search"].get("github", {}), set()),
               Replay("openalex", "paper", d["search"].get("openalex", {}), set()),
               Replay("semantic_scholar", "paper", d["search"].get("semantic_scholar", {}), refused)]
        model = v2_model(key, d["model"])
        for c in model["LLMProfileV2"]["contributions"]:
            c["query"] = ""  # replay the recorded searches unchanged
        _cache[key] = await ResearchPipeline(adapters=ads, llm=FakeLLM(model), verify_urls=False).run(IdeaIn(**d["idea"]))
    return _cache[key]


@pytest.fixture(params=KEYS)
def key(request):
    return request.param


async def test_v2_report_shape(key, v2):
    r = await replay(key)
    assert r.methodology == METHODOLOGY_V2 and r.evaluation is not None
    assert [s.key for s in r.scores] == ["novelty", "similarity", "differentiation", "feasibility", "potential"]
    assert not any(s.key == "research" for s in r.scores)  # literature stays a section, not a score
    for s in r.scores:
        assert s.engine == "v2" and s.state in ("scored", "provisional", "withheld")
        assert (s.value is None) == (s.state == "withheld")
        assert s.value is None or (isinstance(s.value, int) and 0 <= s.value <= 100)
        assert s.next_action and s.explanation
        for c in s.criteria_detail:
            for e in c.evidence:
                assert any(x.id == e.source_id for x in r.sources), e.source_id  # no invented sources survive


async def test_most_dimensions_get_a_number(key, v2):
    """The owner's rule: V2 must not withhold everything. At least three of five get a number."""
    r = await replay(key)
    assert sum(s.state != "withheld" for s in r.scores) >= 3, [(s.key, s.state) for s in r.scores]


async def test_potential_rubric_follows_the_category(key, v2):
    r = await replay(key)
    expected = {"research": "research", "social_impact": "social impact", "software": "software", "ai_ml": "software"}[DATA[key]["idea"]["category"]]
    assert next(s for s in r.scores if s.key == "potential").rubric.endswith(f"({expected})")


async def test_faithfulness_rules_still_hold_under_v2(key, v2):
    r = await replay(key)
    claims = [*r.executive_summary, *r.problem_audience, *r.final_assessment, *r.gaps, r.novelty.statement]
    for c in claims:
        if ig.claims_novelty(c.text):
            assert c.label in ("UNVERIFIED", "NOT_FOUND"), c.text
    promises = ig.commitments(r.idea)
    shown = " ".join(c.text for c in r.problem_audience)
    for sentence in promises.statements:
        assert sentence in shown


async def test_print_table(v2, monkeypatch, capsys):
    """Not an assertion: the per-fixture comparison for the report (pytest -s)."""
    monkeypatch.setenv("EVALUATION_ENGINE", "v2")
    rows = []
    for k in KEYS:
        r = await replay(k)
        old = {s["key"]: s["value"] for s in DATA[k]["before"]["report"]["scores"]}
        states = {s.key: (s.value, s.state[0].upper(), s.confidence[0].upper()) for s in r.scores}
        rows.append((k, old, states))
    with capsys.disabled():
        print()
        for k, old, states in rows:
            print(f"{k:10} old: " + ", ".join(f"{a[:4]}={v}" for a, v in old.items()))
            print(f"{'':10} v2 : " + ", ".join(f"{a[:4]}={v if v is not None else '—'}({st},{cf})" for a, (v, st, cf) in states.items()))


async def test_v2_reports_render_to_pdf(key, v2):
    from app.report.pdf import render_pdf
    r = await replay(key)
    data = render_pdf(r)
    assert data[:4] == b"%PDF" and len(data) > 5000


async def test_old_reports_and_caches_are_not_shown_as_v2(v2):
    """A saved v1 report is marked as made with an earlier method, and model answers are cached per method."""
    from app.llm.prompts import prompt_version
    from app.report.notices import is_outdated
    from app.schemas import METHODOLOGY_V1
    old = Report.model_validate(DATA["gcace"]["before"]["report"])
    assert old.evaluation is None and all(s.engine == "v1" for s in old.scores)
    assert is_outdated(old)
    assert METHODOLOGY_V2 in prompt_version() and METHODOLOGY_V1 not in prompt_version()
