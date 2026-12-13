"""Evaluation Engine V2: the scoring logic, offline.

These tests check relations and rules (monotonicity, weighting, gating, caps, confidence), not
target numbers for any idea. See docs/EVALUATION_V2_DESIGN.md, sections 5 and 9.
"""

import random
from datetime import datetime, timezone

import pytest

from app.research import evaluation as ev
from app.research import rubrics as rb
from app.schemas import Contribution, Source

NOW = datetime(2026, 12, 12, tzinfo=timezone.utc)


def src(i, typ="web", rel=0.7, full=False, owner=None, verification="reachable"):
    md = {"checked_against": "full page"} if full else {}
    if typ == "paper":
        md["authors"] = [owner or f"Author {i}"]
    if typ == "github":
        md["owner"] = owner or f"org{i}"
    url = f"https://{owner or f'site{i}'}.example/page{i}"
    s = Source(id=f"S{i}", type=typ, provider={"web": "tavily", "paper": "openalex", "github": "github"}[typ], title=f"Source {i}",
               url=url, retrieved_at=NOW, excerpt=f"Excerpt of source {i}.", metadata=md, verification=verification)
    s.relevance = rel
    return s


CONTRIBS = [Contribution(id="C1", text="core method", kind="method", essential=True),
            Contribution(id="C2", text="second part", kind="capability", essential=True),
            Contribution(id="C3", text="extra", kind="outcome")]


def ctx(sources=None, comparisons=None, kind="software", category="software", web=1.0, papers=1.0, **kw):
    sources = sources if sources is not None else {s.id: s for s in [src(1), src(2), src(3, owner="other"), src(4, "paper"), src(5, "github")]}
    return ev.Context(sources=sources, contributions=kw.pop("contributions", CONTRIBS), comparisons=comparisons or [], kind=kind,
                      category=category, searches_worked={"web": web, "papers": papers}, **kw)


def crit(key, rating, status="supported", ids=("S1",), quote="", benefit="n/a", contra=(), full=None, applies=True, parts=()):
    return {"criterion": key, "rating": rating, "rating_full": full, "status": status, "reasoning": "r", "source_ids": list(ids),
            "quote": quote, "contradicting_source_ids": list(contra), "benefit": benefit, "applies": applies, "parts": list(parts)}


CLAIM = {"contribution": "a new way to rank the drift alarms", "differs": "existing monitors S1 and S2 rank alarms by size only",
         "test": "compare false alarm rates on a labelled benchmark", "maturity": "design"}


def dim(*criteria, action="", limits=()):
    return {"criteria": list(criteria), "next_action": action, "limitations": list(limits)}


def comparison(sid, contribution=2, problem=2, method=2, capability=2, outcomes=2, covers=("C1",), name=None, typ="product"):
    return ev.compare([(sid, name or sid, typ, {"problem": problem, "contribution": contribution, "methodology": method,
                                                  "capability": capability, "outcomes": outcomes}, list(covers))],
                      CONTRIBS, {sid: src(int(sid[1:]))})[0]


def full_assessment(r=3, ids=("S1",)):
    """Every criterion of every synthesis-rated dimension rated r, citing ids."""
    def all_of(rubric):
        return dim(*[crit(c.key, r, ids=ids, full=r) for c in rubric.criteria])
    return {"novelty_claim": CLAIM, "novelty": all_of(rb.NOVELTY), "differentiation": all_of(rb.DIFFERENTIATION), "feasibility": all_of(rb.FEASIBILITY),
            "potential": all_of(rb.POTENTIAL["software"])}


def score(scores, key):
    return next(s for s in scores if s.key == key)


# ================================================================== arithmetic


def test_every_rubric_sums_to_one_and_has_an_essential_criterion():
    for r in rb.all_rubrics():
        total = sum(c.weight for c in r.criteria) + (sum(r.aggregate[1:]) if r.aggregate else 0)
        assert abs(total - 1) < 1e-9, r.name
        assert r.essential, r.name
        assert all(len(c.anchors) == 5 and all(a.strip() for a in c.anchors) for c in r.criteria)


def test_weighting_is_correct_by_hand():
    # novelty: 0.35*4 + 0.25*0 + 0.20*2 + 0.10*4 + 0.10*0 = 2.2 of 4 -> 55
    assert ev.weighted([(0.35, 4), (0.25, 0), (0.20, 2), (0.10, 4), (0.10, 0)]) == (55, 1.0)


def test_unknown_is_never_zero_and_weights_renormalise():
    assert ev.weighted([(0.5, 4), (0.5, None)]) == (100, 0.5)
    assert ev.weighted([(0.5, None)]) == (None, 0.0)


@pytest.mark.parametrize("seed", range(40))
def test_monotone_in_every_criterion(seed):
    rnd = random.Random(seed)
    weights = [c.weight for c in rb.DIFFERENTIATION.criteria]  # novelty's own aggregation: test_novelty_calibration
    ratings = [rnd.choice([None, 0, 1, 2, 3, 4]) for _ in weights]
    base, _ = ev.weighted(zip(weights, ratings))
    for i, r in enumerate(ratings):
        if r is not None and r < 4:
            up = list(ratings)
            up[i] = r + 1
            assert ev.weighted(zip(weights, up))[0] >= base


def test_identical_assessments_give_identical_scores_in_any_order():
    a = full_assessment(2)
    b = full_assessment(2)
    b["novelty"]["criteria"].reverse()
    comps = [comparison("S1")]
    s1, _ = ev.evaluate(a, ctx(comparisons=comps))
    s2, _ = ev.evaluate(b, ctx(comparisons=comps))
    assert [x.model_dump() for x in s1] == [x.model_dump() for x in s2]


def test_invalid_ratings_are_insufficient_not_clamped():
    c = ctx(comparisons=[comparison("S1")])
    res = ev.assess(rb.NOVELTY, dim(crit("advance", 7), crit("product", -1), crit("service", 2.5),
                                    crit("business", "3"), crit("business", True)), c)
    assert all(r.rating is None and r.status == "insufficient" for r in res)
    assert any("not a rating from 0 to 4" in a for r in res for a in r.adjustments)


def test_missing_criteria_are_not_zero():
    c = ctx(comparisons=[comparison("S1"), comparison("S2")])
    res = ev.assess(rb.DIFFERENTIATION, dim(crit("advantages", 4)), c)
    rated = [r for r in res if r.rating is not None]
    assert len(rated) == 1 and ev.weighted((r.weight, r.rating) for r in res)[0] == 100


# ================================================================== gating


def test_all_insufficient_is_withheld():
    scores, _ = ev.evaluate(None, ctx(assessment_missing="the assessment step failed (quota)"))
    for s in scores:
        assert s.state == "withheld" and s.value is None and s.band == "insufficient" and s.confidence == "low"
        assert s.next_action
    assert "quota" in score(scores, "novelty").criteria_detail[0].reasoning


def test_states_at_the_boundaries():
    comps = [comparison("S1")]
    # differentiation: advantages (essential, 0.30) + improvement 0.25 = 0.55 -> provisional
    d = dim(crit("advantages", 3, status="submission_only", ids=()), crit("improvement", 2))
    s = score(ev.evaluate({"differentiation": d}, ctx(comparisons=comps))[0], "differentiation")
    assert s.state == "provisional" and s.value is not None and abs(s.coverage - 0.55) < 1e-9
    # + distinctiveness 0.20 = 0.75 -> scored
    d["criteria"].append(crit("distinctiveness", 2))
    s = score(ev.evaluate({"differentiation": d}, ctx(comparisons=comps))[0], "differentiation")
    assert s.state == "scored"
    # without the essential criterion: withheld whatever the coverage
    d = dim(crit("improvement", 2), crit("limitations", 3), crit("distinctiveness", 2))
    s = score(ev.evaluate({"differentiation": d}, ctx(comparisons=comps))[0], "differentiation")
    assert s.state == "withheld" and s.value is None
    # coverage under 40%: withheld
    d = dim(crit("advantages", 3, status="submission_only", ids=()))
    s = score(ev.evaluate({"differentiation": d}, ctx(comparisons=comps))[0], "differentiation")
    assert s.state == "withheld" and "30%" in s.explanation


def test_thresholds_are_configurable():
    comps = [comparison("S1")]
    d = dim(crit("advantages", 3, status="submission_only", ids=()), crit("improvement", 2))
    s = score(ev.evaluate({"differentiation": d}, ctx(comparisons=comps, min_coverage=0.5))[0], "differentiation")
    assert s.state == "scored"


def test_not_every_score_is_withheld_with_partial_evidence():
    """Reasonable partial evidence gives provisional scores, not a page of withheld ones."""
    a = {"novelty_claim": CLAIM, "novelty": dim(crit("advance", 3), crit("product", 2), crit("service", 3, status="insufficient")),
         "differentiation": dim(crit("advantages", 3, status="submission_only", ids=()), crit("improvement", 2)),
         "feasibility": dim(crit("implementability", 3, status="submission_only", ids=(), full=2),
                            crit("cost_time", 3, status="submission_only", ids=(), full=1)),
         "potential": dim(crit("usefulness", 3, status="submission_only", ids=()), crit("workflow", 3, status="submission_only", ids=()))}
    scores, _ = ev.evaluate(a, ctx(comparisons=[comparison("S1"), comparison("S2", contribution=1)]))
    states = [s.state for s in scores]
    assert states.count("withheld") == 0, states
    assert states.count("provisional") >= 3


# ================================================================== evidence rules


def test_invented_ids_are_removed_and_flagged():
    c = ctx(comparisons=[comparison("S1")])
    res = ev.assess(rb.POTENTIAL["software"], dim(crit("user_need", 4, ids=("S99",)), crit("usefulness", 3, ids=("S1", "S77"))), c)
    need = next(r for r in res if r.key == "user_need")
    assert need.rating is None and need.status == "insufficient"  # evidence_only, and its only source was invented
    use = next(r for r in res if r.key == "usefulness")
    assert [e.source_id for e in use.evidence] == ["S1"]
    assert any("S77" in f for f in c.flags) and any("S99" in f for f in c.flags)


def test_supported_without_sources_becomes_submission_only():
    c = ctx(comparisons=[comparison("S1")])
    res = ev.assess(rb.POTENTIAL["software"], dim(crit("usefulness", 3, ids=())), c)
    assert next(r for r in res if r.key == "usefulness").status == "submission_only"


def test_same_evidence_is_not_counted_twice_in_a_dimension():
    c = ctx(category="research", kind="research", comparisons=[comparison("S4", typ="paper")])
    p = dim(crit("significance", 3, ids=("S4",), quote="the problem is open"), crit("unresolved", 3, ids=("S4",), quote="the problem is open"))
    res = ev.assess(rb.POTENTIAL["research"], p, c)
    sig, unres = (next(r for r in res if r.key == k) for k in ("significance", "unresolved"))
    assert sig.evidence and not unres.evidence and unres.rating is None  # evidence_only lost its only support
    assert any("not counted twice" in a for a in unres.adjustments)


def test_quotes_are_checked_and_existence_is_separate():
    c = ctx(comparisons=[comparison("S1")], quote_found=lambda q, s: q == "real words here")
    res = ev.assess(rb.DIFFERENTIATION, dim(crit("limitations", 3, ids=("S1",), quote="real words here"),
                                            crit("advantages", 3, ids=("S2",), quote="made up words")), c)
    lim, adv = (next(r for r in res if r.key == k) for k in ("limitations", "advantages"))
    assert lim.evidence[0].quote_checked and lim.evidence[0].exists == "page reachable"
    assert not adv.evidence[0].quote_checked and adv.evidence[0].exists == "page reachable"


def test_proposed_benefits_are_capped_below_demonstrated():
    c = ctx(comparisons=[comparison("S1")])
    prop = ev.assess(rb.DIFFERENTIATION, dim(crit("improvement", 4, benefit="proposed")), c)
    demo = ev.assess(rb.DIFFERENTIATION, dim(crit("improvement", 4, benefit="demonstrated")), c)
    assert next(r for r in prop if r.key == "improvement").rating == 2
    assert next(r for r in demo if r.key == "improvement").rating == 4
    hw = ev.assess(rb.POTENTIAL["hardware"], dim(crit("performance", 4, benefit="proposed")), c)
    assert next(r for r in hw if r.key == "performance").rating == 2


# ================================================================== scenarios


def test_one_highly_overlapping_solution_bounds_novelty_and_sets_similarity():
    comps = [comparison("S1", contribution=4, problem=4, method=4, capability=4, outcomes=4, covers=("C1", "C2"))]
    scores, record = ev.evaluate({"novelty_claim": CLAIM, "novelty": dim(crit("advance", 4), crit("product", 4))}, ctx(comparisons=comps))
    nov, sim = score(scores, "novelty"), score(scores, "similarity")
    assert sim.value == 100 and record.closest_match == "S1"
    core = next(r for r in nov.criteria_detail if r.key == "advance")
    assert core.rating == 1 and any("overlaps the core contribution" in a for a in core.adjustments)
    assert core.contradicted_by  # a big correction is an unresolved contradiction
    assert nov.confidence == "low"


def test_many_irrelevant_competitors_do_not_raise_similarity():
    one = [comparison("S1", contribution=1, problem=1, method=1, capability=1, outcomes=1)]
    many = one + [comparison(f"S{i}", contribution=0, problem=1, method=0, capability=0, outcomes=0, covers=()) for i in range(2, 12)]
    srcs = {f"S{i}": src(i) for i in range(1, 12)}
    a = score(ev.evaluate(None, ctx(sources=srcs, comparisons=one))[0], "similarity")
    b = score(ev.evaluate(None, ctx(sources=srcs, comparisons=many))[0], "similarity")
    assert a.value == b.value == 25


def test_separate_sources_covering_different_components_is_distributed_not_whole():
    comps = [comparison("S1", contribution=2, covers=("C1",)), comparison("S2", contribution=2, covers=("C2",))]
    scores, record = ev.evaluate(None, ctx(comparisons=comps))
    sim = score(scores, "similarity")
    assert sim.value == 50  # the closest single solution, not the union
    assert all(d.covered_by for d in record.distributed if d.essential)
    assert any("Distributed overlap: 2 of 2" in x for x in sim.limitations)


def test_high_similarity_and_high_potential_are_independent():
    comps = [comparison("S1", contribution=4, problem=4, method=4, capability=4, outcomes=4)]
    a = {"potential": dim(crit("usefulness", 4, ids=("S2",)), crit("user_need", 4, ids=("S3",), quote="we need this badly"),
                          crit("workflow", 4, ids=("S2",)), crit("adoption", 4, ids=("S3",)))}
    scores, _ = ev.evaluate(a, ctx(comparisons=comps))
    assert score(scores, "similarity").value == 100 and score(scores, "potential").value == 100


def test_high_novelty_and_low_feasibility():
    comps = [comparison("S1", contribution=0, problem=2, method=0, capability=1, outcomes=1),
             comparison("S2", contribution=0, problem=2, method=1, capability=1, outcomes=1)]
    a = {"novelty_claim": CLAIM, "novelty": dim(*[crit(c.key, 4) for c in rb.NOVELTY.criteria]),
         "feasibility": dim(*[crit(c.key, 0, status="submission_only", ids=(), full=0) for c in rb.FEASIBILITY.criteria])}
    scores, _ = ev.evaluate(a, ctx(comparisons=comps))
    assert score(scores, "novelty").value == 100 and score(scores, "feasibility").value == 0


def test_low_novelty_and_high_differentiation():
    comps = [comparison("S1", contribution=3)]
    a = {"novelty_claim": CLAIM, "novelty": dim(*[crit(c.key, 1) for c in rb.NOVELTY.criteria]),
         "differentiation": dim(crit("advantages", 4), crit("improvement", 4, benefit="demonstrated"), crit("limitations", 4, ids=("S2",)),
                                crit("distinctiveness", 3))}
    scores, _ = ev.evaluate(a, ctx(comparisons=comps))
    assert score(scores, "novelty").value <= 25 and score(scores, "differentiation").value >= 90


def test_research_without_commercial_demand_uses_the_research_rubric():
    c = ctx(category="research", kind="research", comparisons=[comparison("S4", typ="paper")])
    a = {"potential": dim(crit("significance", 3, ids=("S4",)), crit("contribution_value", 3, status="submission_only", ids=()),
                          crit("unresolved", 3, ids=("S4",), quote="remains an open problem"))}
    s = score(ev.evaluate(a, c)[0], "potential")
    assert s.rubric == "Potential (research)" and s.value is not None
    assert not any("customer" in r.name.lower() for r in s.criteria_detail)


def test_missing_or_failed_searches_never_become_novelty():
    a = {"novelty_claim": CLAIM, "novelty": dim(*[crit(c.key, 4) for c in rb.NOVELTY.criteria])}
    comps = [comparison("S1", contribution=1), comparison("S2", contribution=1)]
    failed = score(ev.evaluate(a, ctx(comparisons=comps, web=0.4))[0], "novelty")
    assert failed.state == "withheld" and failed.value is None
    partial = score(ev.evaluate(a, ctx(comparisons=comps, web=0.6))[0], "novelty")
    core = next(r for r in partial.criteria_detail if r.key == "advance")
    assert partial.state == "provisional" and core.rating == 3 and partial.confidence == "low"
    nothing = score(ev.evaluate(a, ctx(comparisons=[]))[0], "novelty")
    assert nothing.state == "withheld"  # nothing to compare with is not originality


def test_failed_searches_still_allow_similarity_from_what_was_found_with_a_warning():
    comps = [comparison("S1", contribution=3)]
    s = score(ev.evaluate(None, ctx(comparisons=comps, web=0.6))[0], "similarity")
    assert s.state == "provisional" and s.value is not None and any("closer solution may have been missed" in x for x in s.limitations)


def test_contradictory_evidence_lowers_confidence():
    srcs = {f"S{i}": src(i, full=True, owner=f"o{i}") for i in range(1, 6)}
    comps = [comparison("S1", covers=("C1", "C2"))]
    clean = {"differentiation": dim(crit("advantages", 3, ids=("S1",)), crit("improvement", 2, ids=("S2",)),
                                    crit("limitations", 3, ids=("S3",)), crit("distinctiveness", 3, ids=("S4",)))}
    contra = {"differentiation": dim(crit("advantages", 3, ids=("S1",)), crit("improvement", 2, ids=("S2",)),
                                     crit("limitations", 3, ids=("S3",), contra=("S5",)), crit("distinctiveness", 3, ids=("S4",)))}
    a = score(ev.evaluate(clean, ctx(sources=srcs, comparisons=comps))[0], "differentiation")
    b = score(ev.evaluate(contra, ctx(sources=srcs, comparisons=comps))[0], "differentiation")
    assert b.confidence == "low" and a.confidence != "low"
    assert b.confidence_parts["consistency"] < a.confidence_parts["consistency"]


def test_insufficient_evidence_for_numerical_scoring():
    a = {"potential": dim(crit("user_need", None, status="insufficient", ids=()), crit("extensibility", 3, status="submission_only", ids=()))}
    s = score(ev.evaluate(a, ctx(comparisons=[comparison("S1")]))[0], "potential")
    assert s.state == "withheld" and s.value is None and "usefulness" in s.next_action.lower()


def test_category_mismatch_is_noted_but_not_overridden():
    c = ctx(category="software", kind="software", comparisons=[comparison("S1")],
            category_note="Your submission reads like research, but it is filed under 'software'.")
    s = score(ev.evaluate(full_assessment(3), c)[0], "potential")
    assert s.rubric == "Potential (software)" and any("reads like research" in x for x in s.limitations)


def test_category_to_rubric_mapping():
    assert rb.potential_rubric("research", "software")[0] == "research"  # the person's category decides
    assert rb.potential_rubric("software", "research")[0] == "software"
    assert rb.potential_rubric("other", "research")[0] == "research"  # only 'other' falls back to the idea type
    assert rb.potential_rubric("other", "service")[0] == "startup"
    assert rb.potential_rubric("social_impact", None)[0] == "social"


def test_unit_economics_problem_sets_economic_sustainability_to_zero():
    c = ctx(category="saas", comparisons=[comparison("S1")], viability_problem="your own figures leave the business nothing per sale")
    res = ev.assess(rb.POTENTIAL["startup"], dim(crit("economics", 3, status="submission_only", ids=())), c)
    assert next(r for r in res if r.key == "economics").rating == 0


# ================================================================== confidence


def test_abstract_only_novelty_is_at_most_medium_and_provisional():
    srcs = {f"S{i}": src(i, "paper", owner=f"a{i}", rel=0.9) for i in range(1, 6)}
    comps = ev.compare([(f"S{i}", f"P{i}", "paper", {"problem": 2, "contribution": 1, "methodology": 1, "capability": 1, "outcomes": 1},
                         ["C1", "C2"]) for i in range(1, 6)], CONTRIBS, srcs)
    a = {"novelty_claim": CLAIM, "novelty": dim(*[crit(c.key, 3, ids=("S1", "S2", "S3", "S4")) for c in rb.NOVELTY.criteria])}
    s = score(ev.evaluate(a, ctx(sources=srcs, comparisons=comps, kind="research", category="research"))[0], "novelty")
    assert s.state == "provisional" and s.confidence in ("low", "medium")
    assert any("abstracts" in x for x in s.confidence_caps) or s.confidence == "low"


def test_duplicate_owner_counts_once():
    srcs = {f"S{i}": src(i, owner="samesite", full=True) for i in range(1, 5)}
    used = list(srcs.values())
    _, parts, _ = ev.confidence_of("differentiation", used, [], ctx(sources=srcs), "scored", {"C1", "C2"})
    assert parts["independence"] == 0.25


def test_mixed_providers_noted():
    c = ctx(comparisons=[comparison("S1")], provider_note="The solutions were compared by groq/x and the criteria rated by gemini/y.")
    scores, record = ev.evaluate(full_assessment(3), c)
    assert any("compared by groq" in x for x in score(scores, "novelty").limitations)
    assert record.notes


def test_non_english_and_very_short_or_long_text():
    a = full_assessment(2)
    for d in a.values():
        for x in d.get("criteria", []):
            x["reasoning"] = "La propuesta reutiliza un método conocido. " * 50
    scores, _ = ev.evaluate(a, ctx(comparisons=[comparison("S1")]))
    assert all(s.value is not None for s in scores)
    assert all(len(r.reasoning) <= 600 for s in scores for r in s.criteria_detail)


def test_feasibility_mvp_and_full_vision_are_separate():
    a = {"feasibility": dim(*[crit(c.key, 4, status="submission_only", ids=(), full=1) for c in rb.FEASIBILITY.criteria])}
    s = score(ev.evaluate(a, ctx(comparisons=[comparison("S1")]))[0], "feasibility")
    assert s.value == 100 and s.variants[0].key == "full_vision" and s.variants[0].value == 25


def test_direct_match_needs_substantive_overlap():
    assert not ev.direct_ok("software", {"problem": 4, "contribution": 1, "capability": 1}, False)  # same domain only
    assert ev.direct_ok("software", {"problem": 3, "contribution": 2}, False)
    assert not ev.direct_ok("research", {"problem": 4, "contribution": 1, "methodology": 2}, True)
    assert ev.direct_ok("research", {"methodology": 3}, True)


def test_contributions_form_a_hierarchy_without_a_fixed_limit():
    """A complex idea keeps all its core contributions; supporting parts hang under the one they serve."""
    from types import SimpleNamespace as NS

    from app.research.understanding import contributions_from
    from app.schemas import IdeaIn
    idea = IdeaIn(title="Agreement study", description="A framework that monitors language model judges with agreement studies and Page-Hinkley detectors.")
    raw = [NS(text=f"core part number {i}", kind="method", query="", supporting=[f"step {i}a", f"step {i}b"]) for i in range(5)]
    out = contributions_from(raw, idea)
    cores = [c for c in out if c.essential]
    assert [c.id for c in cores] == ["C1", "C2", "C3", "C4", "C5"]
    assert [c.id for c in out if c.parent == "C2"] == ["C2.1", "C2.2"]
    assert all(not c.essential for c in out if c.parent)


def _hctx(covers):
    contributions = [Contribution(id="C1", text="core one", essential=True), Contribution(id="C1.1", text="a", parent="C1"),
                     Contribution(id="C1.2", text="b", parent="C1"), Contribution(id="C2", text="core two", essential=True)]
    return ctx(contributions=contributions), covers


def test_coverage_counts_core_contributions_and_supporting_parts_only_partly():
    c, _ = _hctx(set())
    assert c.contribution_coverage({"C1", "C2"}) == 1.0
    assert c.contribution_coverage({"C1"}) == 0.5
    assert c.contribution_coverage({"C1.1", "C1.2"}) == 0.25  # both parts of C1 = half of C1, C2 nothing
    assert c.contribution_coverage({"C1.1"}) == 0.125
    assert c.contribution_coverage({"C1.1", "C1.2", "C2"}) == 0.75
    # adding more supporting parts never makes coverage exceed what the core contributions justify
    assert c.contribution_coverage({"C1.1", "C1.2"}) < c.contribution_coverage({"C1"})


def test_many_contributions_do_not_lower_confidence_on_their_own():
    """Splitting an idea into more parts must not by itself push every dimension under the coverage cap."""
    contributions = [Contribution(id="C1", text="core method", essential=True)] + [
        Contribution(id=f"C1.{i}", text=f"part {i}", parent="C1") for i in range(1, 7)]
    comps = [comparison("S1", covers=("C1",))]
    s = score(ev.evaluate(full_assessment(3), ctx(comparisons=comps, contributions=contributions))[0], "differentiation")
    assert not any("core contributions" in x for x in s.confidence_caps)


def test_v2_answer_schemas_require_every_field_at_every_level():
    """Found in a live run: Gemini left out the optional per-solution overlap ratings, so nothing could be
    compared and similarity and novelty were withheld. Every V2 field is now required (null stays allowed)."""
    from app.llm import prompts as p
    for m in (p.LLMContribution, p.LLMProfileV2, p.LLMOverlap, p.LLMCompetitorV2, p.LLMPaperNoteV2, p.LLMRepoNoteV2,
              p.LLMInterpretationV2, p.LLMCriterion, p.LLMAssessment, p.LLMSynthesisV2):
        sch = m.model_json_schema()
        assert set(sch["required"]) == set(sch["properties"]), m.__name__


def test_a_source_naming_the_ideas_methods_overlaps_on_method_not_just_problem():
    """The GCACE closest-match error: a paper on confidence-sequence detection and change-point estimation was rated as
    overlapping on problem framing only. Its own text names two of the idea's key components, so its
    methodology and capability overlap cannot stay below 3, and the matching contributions count as covered."""
    contributions = [Contribution(id="C1", text="Treat the LLM judge as an instrument", essential=True),
                     Contribution(id="C2", text="Monitor quality with confidence-sequence Page-Hinkley detectors", essential=True),
                     Contribution(id="C2.1", text="Change-point estimation with rotating reference judges", parent="C2")]
    paper = src(44, "paper")
    paper.metadata["components"] = ["Confidence-sequence Page-Hinkley detectors", "Change-point estimation"]
    raw = {"problem": 4, "contribution": 2, "methodology": 1, "capability": 1, "outcomes": 2}
    [c] = ev.compare([("S44", "Who drifted", "paper", raw, ["C1"])], contributions, {"S44": paper})
    assert c.overlap["methodology"] == 3 and c.overlap["capability"] == 3
    assert c.overlap["problem"] == 4 and c.overlap["contribution"] == 2  # only method and capability are checked this way
    assert set(c.covers) == {"C1", "C2", "C2.1"}
    assert any("names 2 of the idea's key components" in n for n in c.notes)


def test_the_method_cross_check_never_lowers_a_rating_and_needs_named_components():
    paper = src(5, "paper")
    raw = {"problem": 4, "contribution": 4, "methodology": 4, "capability": 4, "outcomes": 4}
    paper.metadata["components"] = ["Change-point estimation"]
    [c] = ev.compare([("S5", "x", "paper", raw, ["C1"])], CONTRIBS, {"S5": paper})
    assert c.overlap == raw and not c.notes
    paper.metadata["components"] = []
    low = {"problem": 3, "contribution": 1, "methodology": 0, "capability": 0, "outcomes": 1}
    [c] = ev.compare([("S5", "x", "paper", low, [])], CONTRIBS, {"S5": paper})
    assert c.overlap == low  # same domain, nothing named: stays low


def test_compact_answers_derive_their_status():
    c = ctx(comparisons=[comparison("S1")])
    res = ev.assess(rb.POTENTIAL["software"], [
        {"id": "usefulness", "rating": 3, "src": [], "quote": "", "why": "w", "against": [], "benefit": "n/a", "full": None},
        {"id": "user_need", "rating": 3, "src": ["S2"], "quote": "", "why": "w", "against": [], "benefit": "n/a", "full": None},
        {"id": "workflow", "rating": None, "src": ["S2"], "quote": "", "why": "w", "against": [], "benefit": "n/a", "full": None}], c)
    st = {r.key: r.status for r in res}
    assert st["usefulness"] == "submission_only" and st["user_need"] == "supported" and st["workflow"] == "insufficient"


# ================================================================== overlap consistency (13 Dec 2026)


HIER = [Contribution(id="C1", text="monitoring framework", kind="method", essential=True),
        Contribution(id="C1.1", text="doubly robust estimation", kind="method", essential=False, parent="C1"),
        Contribution(id="C2", text="drift benchmark", kind="outcome", essential=True)]


def compare_one(contribution, covers, method=4):
    ov = {"problem": 3, "contribution": contribution, "methodology": method, "capability": 2, "outcomes": 3}
    return ev.compare([("S1", "S1", "paper", ov, list(covers))], HIER, {"S1": src(1)})[0]


def test_sharing_one_established_technique_is_not_overlap_with_the_whole_contribution():
    """A paper on doubly robust estimation, which the idea uses as one supporting step."""
    c = compare_one(3, ["C1.1"])
    assert c.overlap["contribution"] == 1 and c.overlap["methodology"] == 2
    assert any("only supporting component C1.1" in n for n in c.notes)
    uncapped = ev.whole_overlap({"problem": 3, "contribution": 3, "methodology": 4, "capability": 2, "outcomes": 3})[0]
    assert c.whole_overlap < uncapped  # whole-idea similarity is recomputed


def test_problem_level_similarity_alone_cannot_deliver_the_contribution():
    c = compare_one(4, [])
    assert c.overlap["contribution"] == 1 and c.overlap["methodology"] == 4  # same method on another problem stays possible
    assert c.overlap["problem"] == 3 and any("problem level" in n for n in c.notes)


def test_several_supporting_parts_of_one_core_contribution_count_as_a_significant_part():
    contribs = [Contribution(id="C1", text="framework", kind="method", essential=True),
                Contribution(id="C1.1", text="Page-Hinkley detectors", kind="method", essential=False, parent="C1"),
                Contribution(id="C1.2", text="change-point estimation", kind="method", essential=False, parent="C1"),
                Contribution(id="C1.3", text="agreement study", kind="method", essential=False, parent="C1")]
    ov = {"problem": 4, "contribution": 4, "methodology": 4, "capability": 3, "outcomes": 3}
    c = ev.compare([("S1", "S1", "paper", ov, ["C1.1", "C1.2"])], contribs, {"S1": src(1)})[0]
    assert c.overlap["contribution"] == 2 and c.overlap["methodology"] == 4


def test_a_genuine_core_match_is_unaffected():
    for covers in (["C1"], ["C2"], ["C1", "C1.1"]):
        c = compare_one(4, covers)
        assert c.overlap["contribution"] == 4 and c.overlap["methodology"] == 4 and not c.notes


def test_the_consistency_check_never_raises_a_rating():
    for rating in range(5):
        for covers in ([], ["C1.1"], ["C1"], ["C1.1", "C2"]):
            c = compare_one(rating, covers, method=rating)
            assert c.overlap["contribution"] <= rating and c.overlap["methodology"] <= rating


def test_a_capped_source_no_longer_caps_the_advance_rating():
    comps = [ev.compare([(f"S{i}", f"S{i}", "paper", {"problem": 3, "contribution": 4, "methodology": 4, "capability": 2, "outcomes": 3},
                          ["C1.1"])], HIER, {f"S{i}": src(i)})[0] for i in (1, 2)]
    a = {"novelty_claim": CLAIM, "novelty": dim(crit("advance", 4), crit("product", 4))}
    nov = score(ev.evaluate(a, ctx(comparisons=comps, contributions=HIER))[0], "novelty")
    adv = next(r for r in nov.criteria_detail if r.key == "advance")
    assert not any("already overlaps the core contribution" in x for x in adv.adjustments)
