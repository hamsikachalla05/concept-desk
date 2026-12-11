"""Regression tests for the five problems found in the first live report (9 Dec 2026)."""

import pytest

from app.llm.client import LLMClient
from app.research import feasibility as feas
from app.research.adapters.base import RawResult
from app.research.evidence import EvidenceRegistry
from app.research.fakes import FakeAdapter, FakeLLM
from app.research.pipeline import ResearchPipeline
from app.research.scoring import compute_scores
from app.schemas import Claim, ComparisonRow, Competitor, FeatureComparison, IdeaIn, ProviderStatus

CONCEPT = IdeaIn(
    title="Concept Desk — AI-Powered Idea Validation Platform",
    description="Concept Desk is an AI-powered research and idea validation platform that helps students, developers, "
                "researchers and startup founders investigate ideas before building them. Users submit an idea and the "
                "platform searches existing products, competitors, GitHub repositories and academic research to produce "
                "an evidence-backed report with competitor discovery and prior art search.",
    category="ai_ml",
)


def registry() -> EvidenceRegistry:
    reg = EvidenceRegistry()
    reg.set_idea(CONCEPT.title)
    reg.add(type="web", provider="tavily", title="AIValidate - validate startup ideas", url="https://aivalidate.example/",
            excerpt="AIValidate validates startup ideas with competitor mapping and feasibility scoring.", verification="reachable")
    reg.add(type="web", provider="tavily", title="Preuve AI", url="https://preuve.example/",
            excerpt="Preuve AI validates startup ideas with market research and competitor reports.", verification="reachable")
    return reg


# 1 ---------------------------------------------------------------- claims about your own idea

def test_claim_about_own_idea_is_never_verified():
    reg = registry()
    c = reg.validate_claim(Claim(text="Concept Desk validates startup ideas with competitor mapping and feasibility scoring.",
                                 label="VERIFIED", source_ids=["S1"]))
    assert c.label == "INFERRED" and "your submission" in c.note


def test_description_of_your_idea_without_sources_is_inferred_not_unverified():
    reg = registry()
    c = reg.validate_claim(Claim(text="The proposed platform combines web search, GitHub data and academic papers.", label="UNVERIFIED"))
    assert c.label == "INFERRED" and "your submission" in c.note


def test_market_statistic_about_own_idea_stays_unverified():
    reg = registry()
    c = reg.validate_claim(Claim(text="Concept Desk targets a market worth $3 billion.", label="VERIFIED", source_ids=["S1"]))
    assert c.label == "UNVERIFIED"


# 2 ---------------------------------------------------------------- absence claims

@pytest.mark.parametrize("text", [
    "Academic paper integration is a key feature not offered by any of the identified direct market competitors.",
    "None of the identified startup validation tools integrate academic literature search.",
    "Existing toolkits lack code repository analysis.",
])
def test_absence_claims_are_capped_and_hedged(text):
    reg = registry()
    c = reg.validate_claim(Claim(text=text, label="VERIFIED", source_ids=["S1", "S2"]))
    assert c.label in ("INFERRED", "UNVERIFIED")
    assert c.label != "VERIFIED"
    assert "retrieved" in c.text
    assert "may still offer it" in c.note


def test_hedged_absence_text_is_not_double_hedged():
    reg = registry()
    c = reg.validate_claim(Claim(text="Paper search was not mentioned in the retrieved pages of AIValidate.", label="INFERRED", source_ids=["S1"]))
    assert c.text.count("retrieved") == 1


# 3 ---------------------------------------------------------------- off-topic papers

PAPERS = [
    RawResult("The feasibility of using web-based technology for the management of dredging projects", "https://doi.org/10.5555/dredge",
              "We assess web-based technology for managing dredging projects and their feasibility.", {"doi": "10.5555/dredge", "year": 2004}),
    RawResult("AI, robotics joined for synthesis", "https://doi.org/10.5555/chem",
              "Automated chemical synthesis with AI and robotics.", {"doi": "10.5555/chem", "year": 2020}),
    RawResult("Automating the search for a patent's prior art with full text similarity search", "https://doi.org/10.5555/prior",
              "Prior art search for patents and startup idea validation using similarity search over research papers and products.",
              {"doi": "10.5555/prior", "year": 2019}),
]


def adapters():
    return [
        FakeAdapter("tavily", "web", [RawResult("AIValidate - validate startup ideas", "https://aivalidate.example/",
                                                "AIValidate validates startup ideas with competitor discovery and feasibility scoring.")]),
        FakeAdapter("github", "github", []),
        FakeAdapter("openalex", "paper", PAPERS),
        FakeAdapter("semantic_scholar", "paper", []),
    ]


@pytest.mark.asyncio
async def test_off_topic_papers_are_dropped():
    r = await ResearchPipeline(adapters=adapters(), llm=LLMClient(), verify_urls=False).run(CONCEPT)
    titles = [p.title for p in r.research]
    assert not any("dredging" in t for t in titles)
    assert not any("synthesis" in t for t in titles)
    assert any("prior art" in t for t in titles)
    assert any("academic results were left out" in n for n in r.limitations.notes)


@pytest.mark.asyncio
async def test_model_can_mark_a_paper_unrelated():
    pipe = ResearchPipeline(adapters=adapters(), llm=LLMClient(), verify_urls=False)
    llm = FakeLLM({"LLMInterpretation": {"competitors": [], "papers": [{"source_id": "S2", "relationship": "unrelated", "explanation": "patents only"}]}},
                  fail={"LLMProfile", "LLMSynthesis"})
    pipe.llm = llm
    r = await pipe.run(CONCEPT)
    assert all(p.source_id != "S2" for p in r.research)


# 4 ---------------------------------------------------------------- feasibility rules

def test_investigate_does_not_trigger_payments():
    names = [r.name for r in feas.detect(CONCEPT)]
    assert "Payments or financial data" not in names
    assert "Real-time features" not in names


@pytest.mark.parametrize("text,rule", [
    ("An app that splits rent payments between flatmates", "Payments or financial data"),
    ("A tool that syncs notes across devices in real time", "Real-time features"),
    ("A wearable sensor that tracks posture", "Physical hardware"),
])
def test_real_signals_still_trigger(text, rule):
    idea = IdeaIn(title="Test idea", description=text + " for busy people.", category="other")
    assert rule in [r.name for r in feas.detect(idea)]


def test_factor_note_names_the_trigger_word():
    idea = IdeaIn(title="Rent splitter", description="An app that splits rent payments between flatmates fairly.", category="consumer")
    rules = feas.detect(idea)
    note = next(f.note for f in feas.factors(rules, idea) if f.name == "Payments or financial data")
    assert '"payments"' in note


# 5 ---------------------------------------------------------------- differentiation with thin evidence

def _comp(name, sid, rel=0.9):
    return Competitor(name=name, url=f"https://{name}.example/", source_ids=[sid],
                      description=Claim(text="x", label="VERIFIED", source_ids=[sid]), kind="direct", relevance=rel, label="VERIFIED")


PROVIDERS = [ProviderStatus(provider="tavily", label="t", available=True, queries_ok=4, results=10)]


def test_features_not_seen_never_raise_differentiation():
    """The old score rewarded missing data."""
    comps = [_comp(f"c{i}", f"S{i}", 1.0) for i in range(1, 4)]
    feats = ["a b", "c d"]

    def diff(cell):
        rows = [ComparisonRow(competitor=c.name, source_id=c.source_ids[0], cells={x: cell for x in feats}) for c in comps]
        return next(s for s in compute_scores(comps, FeatureComparison(features=feats, rows=rows), [], [], [], PROVIDERS) if s.key == "differentiation").value

    assert diff("mentioned") == 10
    assert diff("not_found") == 30  # direct competitors exist, whatever we failed to see
