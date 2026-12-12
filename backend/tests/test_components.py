"""Named methods reach the profile's features and the paper searches, and ordinary words do not
switch on complexity factors."""

from app.research import feasibility as feas
from app.research.components import covered, method_components, with_components
from app.research.understanding import heuristic_profile
from app.schemas import IdeaIn

GCACE = ("Production LLM systems are monitored by another LLM acting as a judge. Figure 2 summarises the GCACE pipeline. "
         "It quantifies the judge's measurement error with a Bland-Altman analysis, corrects it with a small human-audit stream using "
         "doubly robust estimation (DRE), and monitors true quality with confidence-sequence Page-Hinkley detectors. Alarms are attributed to "
         "the system, the judge or the input distribution (change-point estimation), and an AI-specific HAZOP ranks the failure modes. "
         "Production traffic is sampled.")


def test_named_methods_are_found():
    comps = method_components(GCACE, exclude="GCACE — Grounded, Calibrated, Audited Control for LLM Evaluation")
    for want in ("doubly robust estimation", "Bland-Altman analysis", "confidence-sequence Page-Hinkley detectors", "change-point estimation", "AI-specific HAZOP"):
        assert want in comps
    assert "GCACE" not in comps  # the idea's own name is not a method


def test_other_fields_and_plain_ideas():
    assert method_components("Soil cores sequenced with 16S amplicon sequencing and modelled with mixed-effects regression.") == \
        ["16S amplicon sequencing", "mixed-effects regression"]
    assert method_components("An app that turns lecture notes into flashcards. We run user testing and a data analysis.") == []


def test_missing_methods_are_added_within_the_query_budget():
    feats, queries = with_components(["Live judge scoring"], ["LLM judge drift", "measurement error of LLM judges", "x", "y"],
                                     ["doubly robust estimation", "Bland-Altman analysis", "change-point estimation"], "LLM")
    assert len(queries) == 4 and queries[:2] == ["LLM judge drift", "measurement error of LLM judges"]
    assert queries[2:] == ["doubly robust estimation LLM", "Bland-Altman analysis LLM"]
    assert all(covered(c, feats) for c in ("doubly robust estimation", "Bland-Altman analysis", "change-point estimation"))


def test_heuristic_profile_carries_the_methods():
    p = heuristic_profile(IdeaIn(title="GCACE — Grounded, Calibrated, Audited Control for LLM Evaluation", description=GCACE,
                                 category="research"))
    assert p.idea_type == "research"
    assert any("doubly robust estimation" in q for q in p.search_queries.academic)
    assert any("Bland-Altman analysis" in f for f in p.key_features)


def _rules(text: str, category="research") -> set[str]:
    return {r.key for r in feas.detect(IdeaIn(title="An idea title", description=text, category=category))}


def test_ordinary_words_do_not_switch_on_factors():
    assert "llm" not in _rules("Figure 2 summarises the pipeline. The summary table lists the results.")
    assert "field_work" not in _rules("Production traffic is sampled and a random sample is reviewed.")
    assert "safety" not in _rules("When the server crashes the job restarts; hash collisions are rare.")
    assert "scraping" not in _rules("Scores are aggregated into a weekly report.")
    assert "finance" not in _rules("The project needs an investment of time from the team.")


def test_explicit_intent_still_counts():
    assert "llm" in _rules("The app summarises lecture notes using an LLM.", "software")
    assert "llm" in _rules("An AI assistant answers questions.", "software")
    assert "field_work" in _rules("We collect soil samples from 40 plots for lab analysis.")
    assert "safety" in _rules("It detects car crashes and calls emergency services.", "hardware")
