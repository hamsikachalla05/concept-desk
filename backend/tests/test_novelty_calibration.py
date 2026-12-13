"""Novelty calibration: does the engine keep an over-generous model from inflating novelty?

Each case gives the engine the same generous model ratings (often 4 on every criterion) and varies only
what the model says the novelty is and what the retrieval found. The rules must keep combinations of
established features, audience adaptations and incremental changes at the low-to-mid anchors, let a new
mechanism with a cited baseline score high, and turn thin retrieval into uncertainty rather than
originality. The assertions are about caps and ordering, not target numbers for any idea.
"""

import itertools

import pytest

from app.llm import prompts
from app.research import evaluation as ev
from app.research import rubrics as rb

from .test_evaluation_v2 import comparison, crit, ctx, dim, score

RANK = {"low": 0, "medium": 1, "high": 2}


def on_topic(n=3, contribution=2):
    """n compared solutions in the same problem area, each overlapping part of the idea."""
    return [comparison(f"S{i}", contribution=contribution, problem=3, method=2, capability=2, outcomes=2,
                       covers=("C1",) if i % 2 else ("C2",)) for i in range(1, n + 1)]


def novelty(kind, rating=4, comps=None, status="supported", ids=("S1", "S2"), web=1.0, papers=1.0):
    a = {"novelty": dim(*[crit(c.key, rating, status=status, ids=ids if status == "supported" else (), novelty=kind)
                          for c in rb.NOVELTY.criteria])}
    scores, _ = ev.evaluate(a, ctx(comparisons=on_topic() if comps is None else comps, web=web, papers=papers))
    return score(scores, "novelty")


def ratings(s):
    return {r.key: r.rating for r in s.criteria_detail}


# ------------------------------------------------------------------ what each kind of novelty can reach


def test_a_commonplace_idea_with_an_unusual_feature_mix_stays_low_to_mid():
    """A to-do app for pet owners with a mood journal: every part exists, the mix is unseen."""
    s = novelty("combination")
    r = ratings(s)
    assert max(r.values()) <= 2 and r["capability"] <= 1
    assert s.value <= 50
    assert any("not by itself originality" in a for x in s.criteria_detail for a in x.adjustments)


def test_an_audience_adaptation_is_application_originality_at_most():
    """An existing mentoring or ride-hailing model brought to a new group or market."""
    s = novelty("adaptation")
    r = ratings(s)
    assert r["application"] <= 2
    assert all(v <= 1 for k, v in r.items() if k != "application")
    assert s.value <= 30


def test_an_incremental_improvement_stays_at_the_middle_anchor():
    s = novelty("incremental")
    assert max(ratings(s).values()) <= 2 and s.value <= 50


def test_a_new_mechanism_with_a_cited_baseline_can_score_high():
    s = novelty("new_mechanism")
    assert s.value >= 75 and max(ratings(s).values()) == 4
    assert not any(x.adjustments for x in s.criteria_detail)


def test_the_kinds_of_novelty_keep_their_order_under_the_same_generous_ratings():
    v = {k: novelty(k).value for k in rb.NOVELTY_TYPES}
    assert v["new_mechanism"] > v["incremental"] >= v["combination"] > v["adaptation"]
    assert v["new_mechanism"] > v["unclear"]


def test_an_unnamed_kind_of_novelty_cannot_be_rated_high():
    a = {"novelty": dim(*[{k: v for k, v in crit(c.key, 4, ids=("S1", "S2")).items() if k != "novelty"}
                          for c in rb.NOVELTY.criteria])}
    s = score(ev.evaluate(a, ctx(comparisons=on_topic()))[0], "novelty")
    assert all(x.novelty_type == "unclear" and x.rating <= 2 for x in s.criteria_detail)


@pytest.mark.parametrize("kind", rb.NOVELTY_TYPES)
def test_low_ratings_are_never_raised_by_the_kind(kind):
    s = novelty(kind, rating=1)
    assert all(r == 1 for r in ratings(s).values())


# ------------------------------------------------------------------ high ratings need a baseline


def test_a_high_rating_from_the_submission_alone_is_capped():
    s = novelty("new_mechanism", status="submission_only")
    assert max(ratings(s).values()) <= 2
    assert any("rests on the submission" in a for x in s.criteria_detail for a in x.adjustments)


def test_a_high_rating_citing_only_sources_that_were_not_compared_is_capped():
    s = novelty("new_mechanism", ids=("S4",))  # S4 exists but is not one of the compared solutions
    assert max(ratings(s).values()) <= 2


def test_the_anchors_say_an_unseen_combination_is_not_originality():
    text = " ".join([rb.NOVELTY.criteria[0].question, *rb.NOVELTY.notes, prompts.ASSESSMENT_ASK])
    assert "not by itself evidence of originality" in text and "not originality" in text
    assert "combination" in rb.NOVELTY.criteria[0].anchors[2] and "combination" not in rb.NOVELTY.criteria[0].anchors[3]
    for c in rb.NOVELTY.criteria:  # no anchor above 2 is met by absence alone
        assert all("no retrieved source" not in a.lower() or "cited" in a.lower() for a in c.anchors[3:]), c.key


# ------------------------------------------------------------------ thin retrieval is uncertainty


def test_thin_retrieval_makes_novelty_uncertain_not_higher():
    ample = novelty("new_mechanism")
    thin = novelty("new_mechanism", comps=on_topic(1))
    assert thin.value <= 50 < ample.value
    assert thin.state == "provisional" and thin.confidence == "low"
    assert any("not finding matches is not originality" in r for r in thin.limitations + [thin.explanation or ""]
               + [str(thin.model_dump())])


def test_off_topic_comparisons_do_not_count_as_a_baseline():
    off = [comparison(f"S{i}", contribution=0, problem=1, method=0, capability=0, outcomes=0, covers=()) for i in range(1, 8)]
    s = novelty("new_mechanism", comps=off)
    assert max(ratings(s).values()) <= 2 and s.state == "provisional" and s.confidence == "low"


def test_no_compared_source_on_any_core_contribution_is_uncertainty():
    comps = [comparison(f"S{i}", contribution=1, problem=3, covers=("C3",)) for i in range(1, 4)]  # C3 is not core
    s = novelty("new_mechanism", comps=comps)
    assert s.state == "provisional" and s.confidence == "low"


def test_failed_or_empty_retrieval_never_scores_novelty():
    assert novelty("new_mechanism", web=0.4).state == "withheld"
    assert novelty("new_mechanism", comps=[]).state == "withheld"


@pytest.mark.parametrize("kind", ["new_mechanism", "combination", "unclear"])
def test_removing_compared_sources_never_raises_novelty(kind):
    """Ratings held fixed; dropping on-topic solutions that only partly overlap must not help."""
    pool = on_topic(4)
    full = novelty(kind, comps=pool)
    for n in range(0, len(pool)):
        for subset in itertools.combinations(pool, n):
            s = novelty(kind, comps=list(subset))
            if s.value is not None:
                assert s.value <= full.value
                assert RANK[s.confidence] <= RANK[full.confidence]
