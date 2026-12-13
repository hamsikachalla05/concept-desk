"""Novelty in two families (research; commercial and social): calibration and generalisation.

The ratings below are written by hand, as a careful reviewer would rate each idea against the
anchors in app/research/rubrics.py; they are inputs, not model output. The tests check what the
engine does with them: the 40/45/15 aggregation, proposed vs evidence-supported originality, the
concrete-claim rule, n/a vs missing evidence, independence, thin retrieval and monotonicity. They
assert caps, states and orderings, not target numbers for any idea. Run with -s for the table of
the 13 calibration ideas from docs/NOVELTY_RUBRIC_FINDINGS.md.
"""

from __future__ import annotations

import itertools
import random

import pytest

from app.llm import prompts
from app.research import evaluation as ev
from app.research import rubrics as rb

from .test_evaluation_v2 import comparison, ctx, score

RANK = {"low": 0, "medium": 1, "high": 2}
CLAIM = {"contribution": "a concrete new element stated in plain words here", "differs": "the closest existing approaches S1 and S2 "
         "lack this element", "test": "a measurement on a held-out benchmark would show it", "maturity": "design"}
NO_CLAIM = {"contribution": "a paradigm-shifting synergy", "differs": "", "test": "", "maturity": "concept"}


def on_topic(n=3):
    """n compared solutions in the same problem area, each overlapping part of the idea."""
    return [comparison(f"S{i}", contribution=2, problem=3, method=2, capability=2, outcomes=2,
                       covers=("C1",) if i % 2 else ("C2",)) for i in range(1, n + 1)]


def row(key, rating, proposed=None, parts=("C1",), status="supported", ids=("S1", "S2"), applies=True):
    return {"id": key, "rating": rating, "src": list(ids) if status == "supported" else [], "quote": "", "why": "hand rating",
            "against": [], "benefit": "n/a", "full": proposed, "applies": applies, "parts": list(parts)}


def na(key):
    return row(key, None, None, parts=(), status="insufficient", applies=False)


def novelty(family, rows, claim=CLAIM, comps=None, web=1.0, papers=1.0):
    a = {"novelty_claim": claim, "novelty": rows}
    c = ctx(comparisons=on_topic() if comps is None else comps, web=web, papers=papers, family=family, family_reason="test")
    scores, record = ev.evaluate(a, c)
    return score(scores, "novelty"), record


def proposed(s):
    return next(v for v in s.variants if v.key == "proposed")


# ================================================================== the 13 calibration ideas
# (family, claim, rows, expert range from the findings document). Ratings are (evidence-supported, proposed).

R, C = "research", "commercial"
IDEAS = {
    "GCACE": (R, CLAIM, [row("advance", 2, 3, ("C2", "C3")), row("method", 2, 3, ("C2", "C3")), row("theory", 1, 3, ("C3",)),
                         row("resource", 2, 3, ("C1.2",)), row("integration", 2, 3, ("C1", "C2", "C3"))], (55, 65)),
    "Velnora": (C, CLAIM, [row("advance", 1, 2), row("product", 1, 1, ("C2",)), row("service", 2, 2, ("C1",)),
                           row("business", 2, 2, ("C1.1",))], (30, 45)),
    "PEAKWATCH": (R, CLAIM, [row("advance", 1, 2), row("method", 1, 1, ("C2",)), na("theory"), na("resource"),
                                 row("integration", 2, 3, ("C1",))], (30, 45)),
    "Food waste": (C, CLAIM, [row("advance", 1, 1), row("product", 1, 2, ("C1",)), row("service", 1, 1, ("C2",)), na("business")], (15, 30)),
    "Concept Desk": (C, CLAIM, [row("advance", 1, 2), row("product", 2, 2, ("C1",)), row("service", 1, 1, ("C2",)), na("business")], (25, 40)),
    "Pet to-do + mood journal": (C, CLAIM, [row("advance", 0, 1), row("product", 1, 1), na("service"), na("business")], (5, 20)),
    "Auto-rickshaw hailing, small towns": (C, CLAIM, [row("advance", 1, 1), row("product", 0, 0), row("service", 1, 1), na("business")], (5, 20)),
    "Known model, new crop dataset": (R, CLAIM, [row("advance", 1, 1), row("method", 1, 1, ("C1",)), na("theory"),
                                                 row("resource", 2, 2, ("C2",)), na("integration")], (20, 35)),
    "Conformal method, cited baseline": (R, CLAIM, [row("advance", 3, 3), row("method", 3, 4), row("theory", 3, 4), na("resource"),
                                                    na("integration")], (70, 80)),
    "Microservices Slack clone": (C, CLAIM, [row("advance", 0, 0), row("product", 0, 0), na("service"), na("business")], (0, 10)),
    "Shared-savings energy audits": (C, CLAIM, [row("advance", 1, 2), row("product", 1, 1, ("C2",)), row("service", 2, 2, ("C2",)),
                                                row("business", 2, 3, ("C1",))], (35, 50)),
    "Helmet crash sensor": (C, CLAIM, [row("advance", 0, 0), row("product", 1, 1), na("service"), na("business")], (5, 20)),
    "Jargon-heavy research": (R, NO_CLAIM, [row("advance", 3, 4), row("method", 3, 4), row("theory", 2, 4, ("C2",)), na("resource"),
                                            row("integration", 3, 4, ("C3",))], (5, 15)),
}
BEFORE = {  # the shared rubric of 3169429, careful ratings (findings document, section 4)
    "GCACE": 43, "Velnora": 39, "PEAKWATCH": 39, "Food waste": 28, "Concept Desk": 39, "Pet to-do + mood journal": 19,
    "Auto-rickshaw hailing, small towns": 16, "Known model, new crop dataset": 22, "Conformal method, cited baseline": 60,
    "Microservices Slack clone": 11, "Shared-savings energy audits": 28, "Helmet crash sensor": 16, "Jargon-heavy research": 25,
}


def run(name):
    family, claim, rows, _ = IDEAS[name]
    comps = on_topic(1) if name == "Jargon-heavy research" else None
    return novelty(family, rows, claim, comps)[0]


def test_print_the_13_ideas(capsys):
    with capsys.disabled():
        print(f"\n{'idea':36} {'before':>6} {'evidence':>9} {'proposed':>9}  expert")
        for name, (_, _, _, rng) in IDEAS.items():
            s = run(name)
            p = proposed(s)
            print(f"{name:36} {BEFORE[name]:>6} {str(s.value) + s.state[0].upper():>9} {str(p.value) + p.state[0].upper():>9}  {rng[0]}-{rng[1]}")


def test_ordinary_ideas_stay_below_substantive_ones():
    ordinary = ["Pet to-do + mood journal", "Microservices Slack clone", "Helmet crash sensor", "Auto-rickshaw hailing, small towns", "Food waste"]
    substantive = ["GCACE", "Conformal method, cited baseline", "Shared-savings energy audits", "Velnora"]
    for o, x in itertools.product(ordinary, substantive):
        assert run(o).value < run(x).value, (o, x)
        assert proposed(run(o)).value < proposed(run(x)).value, (o, x)


def test_a_research_contribution_and_an_incremental_platform_are_told_apart():
    gcace, velnora = run("GCACE"), run("Velnora")
    assert proposed(gcace).value - proposed(velnora).value >= 15
    assert gcace.value > velnora.value
    assert run("Conformal method, cited baseline").value > gcace.value


def test_jargon_earns_no_credit_on_either_assessment():
    s = run("Jargon-heavy research")
    assert s.value <= 25 and proposed(s).value <= 25
    assert s.state == "provisional" and s.confidence == "low"
    assert any("does not state" in a for r in s.criteria_detail for a in r.adjustments)


# ================================================================== unseen cases


def test_a_focused_mathematical_contribution_is_not_penalised_for_lacking_others():
    focused = [row("advance", 3, 4), na("method"), row("theory", 4, 4), na("resource"), na("integration")]
    s, _ = novelty(R, focused)
    assert s.state == "scored" and s.coverage == 1.0 and s.value >= 85
    assert any("shared proportionally" in a for r in s.criteria_detail for a in r.adjustments)
    # the same result with an unrelated axis forced in at 0 scores lower: that is exactly what n/a prevents
    forced, _ = novelty(R, [*focused[:3], row("resource", 0, 0, ("C2",)), na("integration")])
    assert forced.value < s.value


def test_missing_evidence_on_an_additional_contribution_is_not_reassigned():
    rows = [row("advance", 3), row("method", 3), row("resource", None, None, ("C2",), status="insufficient"), na("theory"), na("integration")]
    s, _ = novelty(R, rows)
    assert s.coverage == pytest.approx(0.85) and s.state == "provisional"
    assert "not reassigned" in s.explanation


def test_a_substantive_integration_beats_plumbing_of_the_same_methods():
    deep, _ = novelty(R, [row("advance", 3, 3), row("method", 2, 2, ("C1",)), na("theory"), na("resource"), row("integration", 3, 3, ("C2",))])
    plumbing, _ = novelty(R, [row("advance", 1, 1), row("method", 2, 2, ("C1",)), na("theory"), na("resource"), row("integration", 1, 1, ("C2",))])
    assert deep.value > plumbing.value + 15


def test_an_innovative_business_model_with_simple_technology_counts():
    bm, _ = novelty(C, [row("advance", 3, 3), row("product", 1, 1, ("C2",)), row("service", 1, 1, ("C2",)), row("business", 3, 4, ("C1",))])
    plain, _ = novelty(C, [row("advance", 1, 1), row("product", 1, 1, ("C2",)), row("service", 1, 1, ("C2",)), na("business")])
    assert bm.value >= 60 and plain.value <= 25


def test_an_ordinary_feature_bundle_stays_low_even_if_it_claims_everything():
    bundle, _ = novelty(C, [row("advance", 1, 2), row("product", 1, 2, ("C1",)), row("service", 1, 2, ("C2",)), row("business", 1, 2, ("C3",))])
    assert bundle.value <= 25 and proposed(bundle).value <= 50


def test_unsupported_research_claims_are_capped_on_both_assessments():
    rows = [row("advance", 4, 4, status="submission_only"), row("method", 4, 4, status="submission_only"), na("theory"), na("resource"),
            na("integration")]
    s, _ = novelty(R, rows)
    assert all(r.rating <= 1 for r in s.criteria_detail if r.rating is not None)  # no sources: evidence-supported ≤ 1
    assert proposed(s).value >= 75  # a stated, testable claim may still be judged as proposed
    vague, _ = novelty(R, rows, claim=NO_CLAIM)
    assert proposed(vague).value <= 25  # ...but not without a concrete, testable contribution


def test_an_original_proposal_with_sparse_literature_is_uncertain_not_rejected():
    rows = [row("advance", 4, 4), row("method", 4, 4), row("theory", 3, 3), na("resource"), na("integration")]
    sparse, _ = novelty(R, rows, comps=on_topic(1))
    assert sparse.value <= 50 and sparse.state == "provisional" and sparse.confidence == "low"
    assert proposed(sparse).value >= 90
    nothing, _ = novelty(R, rows, comps=[])
    assert nothing.state == "withheld" and proposed(nothing).value >= 90


def test_serving_a_new_audience_alone_is_not_an_axis():
    assert not any("audience" in c.key for c in rb.NOVELTY_COMMERCIAL.criteria)
    assert "audience" in rb.NOVELTY_COMMERCIAL.criteria[0].anchors[1]
    assert "audience" in rb.NOT_NOVELTY and "audience" in prompts.ASSESSMENT_ASK


def test_an_open_question_is_significance_not_novelty():
    assert not any("question" in c.key or "unresolved" in c.key for c in rb.NOVELTY_RESEARCH.criteria)
    assert rb.POTENTIAL["research"].criterion("unresolved") is not None
    assert "potential" in rb.NOT_NOVELTY and "significance" in prompts.ASSESSMENT_ASK


def test_complexity_and_terminology_are_named_as_not_novelty():
    for r in rb.NOVELTY_RUBRICS.values():
        assert "complexity" in r.notes[0].lower() and "terminology" in r.notes[0].lower()
    assert "complexity alone does not count" in rb.NOVELTY_COMMERCIAL.criterion("product").anchors[3]


# ================================================================== rules


def test_family_follows_the_category_then_the_intended_contribution():
    assert rb.novelty_family("research", "offering", "software")[0] == "research"
    assert rb.novelty_family("social_impact", "knowledge", "research")[0] == "commercial"
    assert rb.novelty_family("ai_ml", "knowledge", "software")[0] == "research"
    assert rb.novelty_family("software", "offering", "research")[0] == "commercial"
    assert rb.novelty_family("other", None, "research")[0] == "research"
    s, rec = novelty(R, IDEAS["GCACE"][2])
    assert rec.novelty_family == "research" and s.rubric == "Novelty (research)" and any("Rubric: research" in n for n in s.notes)


def test_maturity_is_a_label_and_never_changes_a_number():
    rows = IDEAS["GCACE"][2]
    a, rec_a = novelty(R, rows, claim={**CLAIM, "maturity": "concept"})
    b, rec_b = novelty(R, rows, claim={**CLAIM, "maturity": "validated"})
    assert (a.value, proposed(a).value) == (b.value, proposed(b).value)
    assert rec_a.research_maturity == "concept" and any("not publication readiness" in n for n in a.notes)
    c, rec_c = novelty(C, IDEAS["Velnora"][2], claim={**CLAIM, "maturity": "validated"})
    assert rec_c.research_maturity is None and not any("maturity" in n.lower() for n in c.notes)


def test_two_axes_about_the_same_contribution_count_once():
    same, _ = novelty(R, [row("advance", 2), row("method", 3, parts=("C1",)), row("theory", 3, parts=("C1",)), na("resource"), na("integration")])
    roles = {r.key: r.role for r in same.criteria_detail}
    assert roles["theory"].startswith("same contribution")


def test_proposed_is_never_below_evidence_supported():
    rnd = random.Random(7)
    for _ in range(60):
        rows = [row(k, rnd.choice([0, 1, 2, 3, 4]), rnd.choice([None, 0, 1, 2, 3, 4]), parts=(rnd.choice(["C1", "C2", "C3"]),))
                for k in ("advance", "method", "theory", "resource", "integration")]
        s, _ = novelty(R, rows)
        for e, p in zip(s.criteria_detail, proposed(s).criteria_detail):
            if e.rating is not None:
                assert p.rating is not None and p.rating >= e.rating


@pytest.mark.parametrize("seed", range(30))
def test_raising_any_rating_never_lowers_novelty(seed):
    rnd = random.Random(seed)
    keys = [c.key for c in rb.NOVELTY_RESEARCH.criteria]
    base = [[k, rnd.choice([0, 1, 2, 3]), rnd.choice(["C1", "C2", "C3"]), rnd.random() < 0.8 or k == "advance"] for k in keys]

    def value(spec):
        rows = [row(k, r, r, parts=(p,)) if ap else na(k) for k, r, p, ap in spec]
        s, _ = novelty(R, rows)
        return s.value, proposed(s).value

    v0 = value(base)
    for i in range(len(base)):
        if base[i][3] and base[i][1] < 4:
            up = [list(x) for x in base]
            up[i][1] += 1
            v1 = value(up)
            assert v1[0] >= v0[0] and v1[1] >= v0[1]


@pytest.mark.parametrize("name", ["GCACE", "Velnora", "Conformal method, cited baseline"])
def test_removing_compared_sources_never_raises_evidence_supported_novelty(name):
    family, claim, rows, _ = IDEAS[name]
    pool = on_topic(4)
    full, _ = novelty(family, rows, claim, pool)
    for n in range(len(pool)):
        for subset in itertools.combinations(pool, n):
            s, _ = novelty(family, rows, claim, list(subset))
            if s.value is not None:
                assert s.value <= full.value and RANK[s.confidence] <= RANK[full.confidence]
            assert proposed(s).value == proposed(full).value  # retrieval does not move the proposed assessment


def test_failed_searches_withhold_evidence_supported_novelty():
    s, _ = novelty(R, IDEAS["GCACE"][2], web=0.4)
    assert s.state == "withheld" and proposed(s).value is not None
