"""Manually reviewed source-level decisions. No private submissions or new citations."""
from types import SimpleNamespace

import pytest

from app.research import relevance as rel
from app.research.fakes import FakeLLM
from app.research.pipeline import ResearchPipeline, STORE_DOMAINS
from app.research.sections import OVERCLAIM_RE
from app.research.understanding import heuristic_profile, refine
from app.schemas import IdeaIn
from app.uploads.draft import _check_preferences
from app.uploads.schemas import FieldDraft
from .test_qualitative import DATA, replay


# Positive control names appear in descriptions of these actual offerings.
# Negative controls are repository titles, a publisher, and a company named
# in a market report. This is a closed subset, not an exhaustive market list.
REVIEWED = {
    "concept": ({"IdeaValidationPro", "Koncept AI"}, {"2DimeADozen", "3ValidatorAI", "4IdeaBuddy"}),
    "foodwaste": ({"MessForecast", "MealPe Mess Manager"},
                  {"hostel-mess-food-wastage-prediction", "Smartplate-AI", "Food-Waste-Prediction"}),
    "peak": ({"GLOF Monitor"}, {"Satpalda"}),
    "gcace": (set(), {"Dynatrace Inc."}),
    "velnora": ({"MicroMentor", "Women Entrepreneurship Platform"}, set()),
}


@pytest.mark.parametrize("key", REVIEWED)
async def test_reviewed_identities(key, monkeypatch):
    r = await replay(key, "qualitative", monkeypatch)
    found = {c.name for c in r.competitors}
    expected, excluded = REVIEWED[key]
    assert expected <= found and not found & excluded
    assert all(c.features_matched for c in r.competitors if c.kind == "direct")
    assert all(p.research_role and p.explanation.text for p in r.research)
    assert all(x.relevance_note for x in r.open_source)
    assert all(e.support for s in r.sections for e in s.evidence if s.written_by == "model")


@pytest.mark.parametrize("key", REVIEWED)
def test_functional_planning(key):
    idea = IdeaIn(**DATA[key]["idea"])
    p = heuristic_profile(idea)
    refine(idea, p)
    q = p.search_queries
    assert q.web and q.academic and q.github
    assert q.web[0] != idea.title
    assert list(rel.diverse(q.web)) == q.web
    if key in ("gcace", "peak"):
        assert p.research_methods or p.mechanisms


def test_heading_and_instructions_are_not_capabilities():
    assert not rel.method("CONCEPT") and not rel.method("problems require validation")
    assert rel.method("Doubly robust estimation")
    fields = {"tech_preferences": FieldDraft(value="Python. Investigate demand. Assess feasibility.")}
    _check_preferences(fields)
    assert fields["tech_preferences"].value == "Python" and fields["tech_preferences"].flags


@pytest.mark.parametrize("title,expected", [
    ("My Skincare Routines App - App Store", "My Skincare Routines"),
    ("Skin Bliss: Skincare Routines | MWM", "Skin Bliss"),
    ("MealPe Mess Manager | Institutional Mess Management Software", "MealPe Mess Manager"),
])
def test_listing_identity(title, expected):
    assert rel.listed_product(title) == expected


def test_marketplace_and_retailer():
    page = SimpleNamespace(url="https://apps.apple.com/app", title="My Skincare Routines App", excerpt="")
    assert rel.page_role(page, STORE_DOMAINS, False) == "marketplace"
    page.url, page.excerpt = "https://example.org/item", "Add to cart"
    assert rel.page_role(page, STORE_DOMAINS, False) == "retailer"


def test_novelty_is_not_project_sequence():
    assert not OVERCLAIM_RE.search("Build the first prototype around manual selection.")
    assert OVERCLAIM_RE.search("The first prototype to solve this problem.")
    assert OVERCLAIM_RE.search("The first system of its kind.")


@pytest.mark.parametrize("text,claim,ok", [
    ("Predict turnout, plan kitchen quantities and reduce food waste.", "Plan kitchen quantities and predict turnout.", True),
    ("Predict turnout, plan kitchen quantities and reduce food waste.", "Predict turnout and automate billing.", False),
    ("The device cannot detect falls.", "The device can detect falls.", False),
    ("The study included 12 participants.", "The study included 42 participants.", False),
    ("The scanner identifies ingredients.", "The scanner identifies ingredients with clinical accuracy.", False),
    ("Ingredient conflict detection across your shelf.", "Detect ingredient conflicts.", True),
])
def test_specific_support(text, claim, ok):
    assert rel.support(claim, [text]) is ok


async def test_targeted_official_pass_only_interprets_fresh_ids():
    llm = FakeLLM({"WebBatch": dict(competitors=[], needs=[], irrelevant_web=[], background_web=["S1", "S2", "S99"])})
    p = ResearchPipeline(adapters=[], llm=llm, verify_urls=False)
    for url in ("https://example.org/old", "https://example.org/new"):
        p.registry.add(type="web", provider="tavily", title="Page", url=url)
    p.candidates.add("S1")
    idea = IdeaIn(**DATA["concept"]["idea"])
    await p._new_sites([], idea, heuristic_profile(idea))
    await p._new_sites([], idea, heuristic_profile(idea))
    assert p.interpreted == {"S2"} and p.batches == [["S2"]]


def test_publisher_vs_own_product():
    src = SimpleNamespace(excerpt="Read our guide by Summit.")
    assert not rel.identifies_product(src, "Summit")
    src.excerpt = "Summit is a route planning app."
    assert rel.identifies_product(src, "Summit")


def test_multiple_products_from_one_source():
    p = ResearchPipeline(adapters=[], llm=FakeLLM({}), verify_urls=False)
    rows = [SimpleNamespace(name=name, source_id="S1", source_ids=["S1"]) for name in ("North", "South")]
    p._keep_overlaps(SimpleNamespace(competitors=rows, papers=[], repositories=[]), rows)
    assert [item[1] for item in p.overlaps] == ["North", "South"]


def test_shared_domain_does_not_prove_method_overlap():
    matches = {"problem": 3, "capability": 3}
    assert rel.paper_role("direct", ["radar"], ["radar"], True, matches) == "direct"
    assert rel.paper_role("direct", [], [], True, matches) == "related"
    assert rel.paper_role("background", ["radar"], ["radar"], False, matches) == "transferable"
    assert rel.paper_role("direct", [], [], True, {}) == "background"
    assert rel.paper_role("background", [], [], True,
                          dict(problem=1, contribution=0, methodology=1, capability=0, outcomes=0)) == "unrelated"
    assert rel.paper_role("background", ["topic"], [], True,
                          dict(problem=2, contribution=1, methodology=1, capability=1, outcomes=1)) == "background"
    assert rel.paper_role("background", [], [], True, dict(problem=1)) == "background"


def test_neural_model_paraphrase():
    assert rel.support("Neural architecture integrating user behavior and ingredient information for recommendations.",
                       ["Recommendations use a neural model that integrates user behavior and ingredient-level product information."])


def test_interdisciplinary_method_needs_local_evidence():
    profile = SimpleNamespace(mechanisms=[], research_methods=["time series segmentation"])
    s = SimpleNamespace(title="Time series analysis", excerpt="Other work studies image segmentation.", metadata={})
    assert not rel.shared_methods(s, profile.research_methods, profile)
    s.excerpt = "Time series segmentation for financial data."
    assert rel.shared_methods(s, profile.research_methods, profile) == set(profile.research_methods)
