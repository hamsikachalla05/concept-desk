"""Scores must follow the evidence: identical evidence gives identical scores, and less evidence
never makes an idea look more different or more novel, only less certain.

All offline: recorded fixtures and made-up competitors, no live calls."""

import pytest

from app.research.scoring import compute_scores
from app.schemas import Claim, ComparisonRow, Competitor, FeatureComparison, ProviderStatus, Source

FEATS = ["predict demand", "track attendance", "menu preferences", "weather data"]


def _src(i):
    return Source(id=f"S{i}", type="web", provider="tavily", title=f"Product {i}", url=f"https://p{i}.example/", retrieved_at="2026-12-12T00:00:00Z",
                  excerpt="", metadata={"components": FEATS[:2]}, relevance=0.8, verification="reachable")


def _comp(i, kind, shown):
    c = Competitor(name=f"Product {i}", url=f"https://p{i}.example/", source_ids=[f"S{i}"], kind=kind, relevance=0.8, label="VERIFIED",
                   description=Claim(text=f"Product {i} does it.", label="VERIFIED", source_ids=[f"S{i}"]))
    row = ComparisonRow(competitor=c.name, source_id=f"S{i}", cells={f: ("mentioned" if j < shown else "not_found") for j, f in enumerate(FEATS)})
    return c, row


def _scores(comps, web_ok=4, web_failed=0, needs=0):
    cs, rows = zip(*comps) if comps else ((), ())
    providers = [ProviderStatus(provider="tavily", label="Web", available=True, queries_ok=web_ok, queries_failed=web_failed)]
    need = [Claim(text='Documented need: "kitchens waste food"', label="VERIFIED", source_ids=["S90"])] * needs
    sources = [_src(i) for i in range(1, 10)] + [_src(90)]
    out = compute_scores(list(cs), FeatureComparison(features=FEATS, rows=list(rows)), [], [], [], providers, sources=sources, needs=need,
                         components=FEATS)
    return {s.key: s for s in out}


RANK = {None: -1}


def test_identical_evidence_gives_identical_scores():
    comps = [_comp(1, "direct", 3), _comp(2, "indirect", 1), _comp(3, "alternative", 0)]
    first = [(s.key, s.value, s.confidence, s.inputs) for s in _scores(comps, needs=1).values()]
    for _ in range(5):
        assert [(s.key, s.value, s.confidence, s.inputs) for s in _scores(comps, needs=1).values()] == first


def test_a_competitor_showing_most_features_counts_as_close_whatever_its_label():
    # The model's direct/indirect label varies from run to run; the page's own words do not.
    as_direct = _scores([_comp(1, "direct", 3), _comp(2, "alternative", 0)])
    as_indirect = _scores([_comp(1, "indirect", 3), _comp(2, "alternative", 0)])
    assert as_direct["similarity"].value == as_indirect["similarity"].value == 70
    assert as_direct["differentiation"].value == as_indirect["differentiation"].value == 30


@pytest.mark.parametrize("found", [
    [_comp(1, "direct", 3), _comp(2, "direct", 2), _comp(3, "indirect", 1)],
    [_comp(1, "indirect", 1), _comp(2, "indirect", 0)],
])
def test_failed_searches_never_raise_differentiation_and_always_lower_confidence(found):
    order = ["low", "medium", "high"]
    full = _scores(found, web_ok=4, web_failed=0, needs=1)
    # Half the web searches failed: the competitors that would have come from them are missing.
    half = _scores(found[:1], web_ok=2, web_failed=2, needs=1)
    nothing = _scores([], web_ok=0, web_failed=4, needs=0)  # nothing retrieved: no quoted need either
    for key in ("differentiation", "opportunity"):
        a, b = full[key].value, half[key].value
        assert b is None or a is None or b <= a, (key, a, b)
        assert nothing[key].value is None
    for key in ("similarity", "differentiation"):
        if half[key].value is not None:
            assert order.index(half[key].confidence) < order.index(full[key].confidence) or full[key].confidence == "low"
    assert nothing["similarity"].value is None


def test_absence_of_competitors_after_failed_searches_is_not_differentiation():
    half = _scores([_comp(1, "indirect", 0)], web_ok=1, web_failed=3, needs=1)
    assert half["differentiation"].value is None
    assert "searches failed" in half["differentiation"].explanation


async def test_the_full_offline_pipeline_is_deterministic():
    from tests.test_research_fixes import DATA, Replay  # noqa: PLC0415
    from app.research.fakes import FakeLLM
    from app.research.pipeline import ResearchPipeline
    from app.schemas import IdeaIn

    def strip(r):
        return [(s.key, s.value, s.confidence, {k: v for k, v in s.inputs.items()}) for s in r.scores], \
               [(c.label, c.text) for c in [*r.executive_summary, *r.final_assessment, r.novelty.statement]], [p.source_id for p in r.research]

    for key in ("foodwaste", "gcace"):
        d = DATA[key]
        runs = []
        for _ in range(3):
            ads = [Replay("tavily", "web", d["search"].get("tavily", {})), Replay("github", "github", d["search"].get("github", {})),
                   Replay("openalex", "paper", d["search"].get("openalex", {})), Replay("semantic_scholar", "paper", d["search"].get("semantic_scholar", {}))]
            runs.append(strip(await ResearchPipeline(adapters=ads, llm=FakeLLM(d["model"]), verify_urls=False).run(IdeaIn(**d["idea"]))))
        assert runs[0] == runs[1] == runs[2], key
