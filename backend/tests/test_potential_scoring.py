"""Potential (the "opportunity" score) counts each piece of evidence once, and uses criteria that fit the kind of idea.

Commercial ideas: demand quoted from independent sources, plus feasibility (and unit economics where stated).
Research ideas: papers stating the problem is unresolved, a body of related work, plus methodological feasibility.
A need written only in the submission is never demand evidence. All offline, with made-up sources."""

import pytest

from app.research.feasibility import Rule
from app.research.scoring import compute_scores
from app.schemas import Claim, ComparisonRow, Competitor, FeasibilityFactor, FeatureComparison, Paper, ProviderStatus, Source

FEATS = ["book a tutor", "pay per lesson", "parent progress report", "offline mode"]
ORDER = ["low", "medium", "high"]


def web(i, domain=None, typ="web"):
    return Source(id=f"S{i}", type=typ, provider="openalex" if typ == "paper" else "tavily", title=f"Source {i}",
                  url=f"https://{domain or f'site{i}'}.example/{i}", retrieved_at="2026-12-12T00:00:00Z", excerpt="",
                  metadata={"components": FEATS[:3], "authors": [f"Author {i}"]}, relevance=0.8, verification="reachable")


def need(i):
    return Claim(text=f'Documented need: "parents cannot find affordable tutors ({i})"', label="VERIFIED", source_ids=[f"S{i}"])


def comp(i, kind="direct", shown=0):
    c = Competitor(name=f"Rival {i}", url=f"https://r{i}.example/", source_ids=[f"S{i}"], kind=kind, relevance=0.8, label="VERIFIED",
                   description=Claim(text=f"Rival {i} does this.", label="VERIFIED", source_ids=[f"S{i}"]))
    return c, ComparisonRow(competitor=c.name, source_id=f"S{i}", cells={f: ("mentioned" if j < shown else "not_found") for j, f in enumerate(FEATS)})


def paper(i, rel="direct"):
    return Paper(source_id=f"S{i}", title=f"Paper {i}", authors=[f"Author {i}"], year=2024, venue=None, doi=None, url=f"https://doi.org/10.1/{i}",
                 relationship=rel, explanation=Claim(text="Related.", label="INFERRED"), relevance=0.8, citation_count=0, label="VERIFIED",
                 abstract=None, cross_verified=False)


def factors(level_high: int):
    return [FeasibilityFactor(name=f"Hard part {i}", level="high", note="") for i in range(level_high)] or \
           [FeasibilityFactor(name="Ordinary part", level="low", note="")]


def score(comps=(), needs=(), papers=(), kind="software", hard=0, viability=None, sources=None, web_ok=4, web_failed=0):
    cs, rows = zip(*comps) if comps else ((), ())
    providers = [ProviderStatus(provider="tavily", label="Web", available=True, queries_ok=web_ok, queries_failed=web_failed),
                 ProviderStatus(provider="openalex", label="OpenAlex", available=True, queries_ok=3)]
    srcs = sources or [web(i) for i in range(1, 40)]
    out = compute_scores(list(cs), FeatureComparison(features=FEATS, rows=list(rows)), [], list(papers), [], providers, sources=srcs,
                         needs=list(needs), kind=kind, factors=factors(hard), components=FEATS, viability=viability)
    return {s.key: s for s in out}


def test_a_stated_need_is_counted_once_and_changes_only_potential():
    crowded = [comp(1, "direct", 3), comp(2, "indirect")]
    without, with_need = score(crowded), score(crowded, needs=[need(20)])
    changed = [k for k in without if without[k].value != with_need[k].value]
    assert changed == ["opportunity"]
    assert "stated_needs" not in with_need["differentiation"].inputs
    assert with_need["opportunity"].inputs.get("differentiation") is None  # potential does not build on differentiation


def test_a_need_only_in_the_submission_gives_no_demand_credit():
    # The pipeline only passes needs quoted from retrieved sources; one citing no retrieved source is ignored.
    own = Claim(text='Documented need: "parents struggle to find tutors"', label="INFERRED", source_ids=[])
    s = score([comp(1, "indirect")], needs=[own])
    assert s["opportunity"].value is None
    assert "not evidence of demand" in s["opportunity"].explanation


def test_several_needs_from_one_site_count_as_one_source():
    same_site = [web(i, domain="onesite") for i in (20, 21, 22)]
    s = score([comp(1, "indirect")], needs=[need(20), need(21), need(22)], sources=[web(1), *same_site])
    assert s["opportunity"].inputs["independent_need_sources"] == 1 and s["opportunity"].value == 50


def test_insufficient_evidence_gives_no_score_and_low_confidence():
    s = score([], needs=[])
    assert s["opportunity"].value is None and s["opportunity"].confidence == "low"
    assert s["differentiation"].value is None and s["similarity"].value is None
    half = score([comp(1, "indirect")], needs=[need(20), need(21)], web_ok=2, web_failed=2)
    full = score([comp(1, "indirect")], needs=[need(20), need(21)])
    assert ORDER.index(half["opportunity"].confidence) < ORDER.index(full["opportunity"].confidence) or full["opportunity"].confidence == "low"


def test_a_crowded_market_can_still_have_high_potential():
    crowded = [comp(i, "direct", 3) for i in (1, 2, 3)]
    s = score(crowded, needs=[need(20), need(21)])
    assert s["similarity"].value == 90 and s["differentiation"].value == 10
    assert s["opportunity"].value == 70  # proven demand, buildable, whatever the competition


def test_a_novel_but_hard_idea_gets_its_potential_capped():
    s = score([comp(1, "indirect")], needs=[need(20), need(21)], hard=3)
    assert s["similarity"].value == 30 and s["differentiation"].value == 50
    assert s["feasibility"].value <= 30
    assert s["opportunity"].value == 30 and "feasibility" in s["opportunity"].explanation


def test_figures_that_leave_nothing_per_sale_cap_commercial_potential():
    s = score([comp(1, "indirect")], needs=[need(20), need(21)], viability="your own figures leave the business ₹0 of each ₹40 payment")
    assert s["opportunity"].value == 30 and "₹0" in s["opportunity"].explanation


def test_research_potential_uses_unresolved_problems_in_papers_not_web_demand():
    papers_src = [web(i, typ="paper") for i in (30, 31, 32)]
    kept = [paper(30), paper(31, "background"), paper(32, "background")]
    sources = [web(20), *papers_src]
    # A web page saying people want it is demand, not a scientific gap.
    only_web = score(papers=kept, needs=[need(20)], kind="research", sources=sources)
    assert only_web["opportunity"].value is None and "unresolved" in only_web["opportunity"].explanation
    gap = [Claim(text=f'Documented need: "detecting drift without labels remains an open problem ({i})"', label="VERIFIED", source_ids=[f"S{i}"])
           for i in (30, 31)]
    s = score(papers=kept, needs=gap, kind="research", sources=sources)
    assert s["opportunity"].value == 70 and s["opportunity"].inputs["unresolved_problem_sources"] == 2
    thin = score(papers=kept[:1], needs=gap[:1], kind="research", sources=sources)
    assert thin["opportunity"].value == 50 and "significance" in thin["opportunity"].explanation
    hard = score(papers=kept, needs=gap, kind="research", sources=sources, hard=2)
    assert hard["opportunity"].value == 30


def test_the_same_evidence_is_judged_differently_for_a_study_and_a_product():
    sources = [web(20), *[web(i, typ="paper") for i in (30, 31, 32)]]
    kept = [paper(30), paper(31), paper(32)]
    needs = [need(20)]
    product = score(papers=kept, needs=needs, sources=sources)
    study = score(papers=kept, needs=needs, kind="research", sources=sources)
    assert product["opportunity"].value == 50 and study["opportunity"].value is None
    assert product["opportunity"].criteria != study["opportunity"].criteria
