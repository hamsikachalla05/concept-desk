"""Duplicates are merged and weak matches dropped (problems seen in the 11 Dec 2026 runs)."""

import logging

import pytest

from app.llm.client import LLMClient
from app.llm.prompts import LLMCompetitor, LLMInterpretation
from app.research.adapters.base import RawResult
from app.research.evidence import EvidenceRegistry
from app.research.fakes import FakeAdapter
from app.research.pipeline import ResearchPipeline, is_non_product_page
from app.research.text import product_key, registrable_domain

from .test_live_regression import CONCEPT, failing_run_profile
from .test_live_regression import planned  # noqa: F401 - fixture


def pipe(web=(), github=(), papers=(), s2=()):
    return ResearchPipeline(adapters=[
        FakeAdapter("tavily", "web", list(web)), FakeAdapter("github", "github", list(github)),
        FakeAdapter("openalex", "paper", list(papers)), FakeAdapter("semantic_scholar", "paper", list(s2)),
    ], llm=LLMClient(), verify_urls=False)


def from_llm(pages):
    """Run the model-competitor path over (name, url, relevance) pages."""
    p = pipe()
    comps = []
    for name, url, rel in pages:
        s = p.registry.add(type="web", provider="tavily", title=f"{name} - idea validation", url=url,
                           excerpt=f"{name} validates startup ideas.", verification="reachable")
        s.relevance = rel
        comps.append(LLMCompetitor(source_id=s.id, name=name, kind="direct", description=f"{name} validates startup ideas.", features_matched=[]))
    return p, p._competitors_from_llm(LLMInterpretation(competitors=comps, papers=[]), failing_run_profile(CONCEPT))


# ------------------------------------------------------------------ competitors


def test_same_product_at_two_addresses_is_one_competitor():
    p, out = from_llm([("Koncept AI", "https://konceptai.site/", 0.3), ("koncept.ai", "https://konceptai.in/", 0.6)])
    assert len(out) == 1
    assert out[0].url == "https://konceptai.in/" and out[0].relevance == 0.6  # best match leads
    assert set(out[0].source_ids) == {"S1", "S2"}
    # the description still cites only the page it came from
    assert out[0].description.source_ids == ["S2"]
    # a name-only merge is disclosed
    assert any("merged" in f.message and f.severity == "info" for f in p.registry.flags)


def test_same_website_is_one_competitor():
    _, out = from_llm([("IdeaProof", "https://ideaproof.io/a", 0.6), ("IdeaProof Reports", "https://app.ideaproof.io/b", 0.4)])
    assert len(out) == 1 and set(out[0].source_ids) == {"S1", "S2"}


def test_different_products_stay_separate():
    _, out = from_llm([("IdeaValidationPro", "https://ideavalidationpro.com", 0.6), ("IdeaValidation.ai", "https://ideavalidations.com", 0.5),
                       ("AppOne", "https://one.vercel.app", 0.4), ("AppTwo", "https://two.vercel.app", 0.4)])
    assert len(out) == 4


def test_name_and_domain_keys():
    assert product_key("Koncept AI") == product_key("koncept.ai") == product_key("KonceptAI")
    assert product_key("IdeaValidationPro") != product_key("IdeaValidation.ai")
    assert product_key("AI") == "ai"
    assert registrable_domain("https://app.example.co.uk/x") == "example.co.uk"
    assert registrable_domain("https://www.example.com") == "example.com"


# ------------------------------------------------------------------ social and aggregator pages


@pytest.mark.parametrize("url", [
    "https://www.instagram.com/popular/idea-validation-ai", "https://www.instagram.com/explore/tags/ideas/",
    "https://www.linkedin.com/posts/someone_ideola-activity-1", "https://uk.linkedin.com/company/x", "https://x.com/a/status/1",
    "https://www.trendingaitools.com/ai-tools/founderpal", "https://site.example/hashtag/startup", "https://www.pinterest.com/pin/1",
])
def test_social_and_aggregator_pages_are_not_products(url):
    assert is_non_product_page(url)


@pytest.mark.parametrize("url", ["https://konceptai.in", "https://startupconcept.ai/how-it-works", "https://netflix.com/x", "https://posts.example/"])
def test_product_sites_are_products(url):
    assert not is_non_product_page(url)


def test_instagram_page_is_not_a_competitor_but_stays_a_source():
    p, out = from_llm([("Idea Validation Ai", "https://www.instagram.com/popular/idea-validation-ai", 0.9),
                       ("GooValid", "https://goovalid.com", 0.5)])
    assert [c.name for c in out] == ["GooValid"]
    assert any("instagram" in s.url for s in p.registry.all())


async def test_rule_based_path_merges_and_skips_social_pages_too(planned):  # noqa: F811
    text = "Koncept AI validates startup ideas with competitor discovery, market research and technical feasibility."
    r = await pipe(web=[RawResult("Koncept AI", "https://konceptai.in", text), RawResult("Koncept AI", "https://konceptai.site", text),
                        RawResult("Koncept AI on Instagram", "https://www.instagram.com/konceptai", text)]).run(CONCEPT)
    assert len(r.competitors) == 1 and "instagram" not in r.competitors[0].url
    assert {s.id for s in r.sources} >= set(r.competitors[0].source_ids)


def test_product_named_in_someone_elses_list_is_not_linked_as_a_competitor():
    _, out = from_llm([("BrowseAgent", "https://reviews.example/top-10-ai-tools", 0.9), ("Competely", "https://other.example/blog/tools", 0.8),
                       ("Preuve", "https://preuve.ai/blog/is-my-idea-taken", 0.7)])
    assert [c.name for c in out] == ["Preuve"]  # its own blog is still its own site


# ------------------------------------------------------------------ papers

TITLE = "Automating the search for a patent's prior art with a full text similarity search"


def add(reg, title=TITLE, url="https://doi.org/10.5555/a", provider="openalex", **meta):
    return reg.add(type="paper", provider=provider, title=title, url=url, metadata=meta)


def test_duplicate_paper_by_doi():
    reg = EvidenceRegistry()
    a = add(reg, doi="10.5555/A")
    b = add(reg, title="Another title for the very same paper", url="https://x.example/p", provider="semantic_scholar",
            doi="https://doi.org/10.5555/a", abstract="text")
    assert a is b and len(reg.all()) == 1
    assert a.metadata["cross_verified"] and a.metadata["abstract"] == "text"


def test_duplicate_paper_by_title_ignores_quotes_case_and_fills_gaps():
    reg = EvidenceRegistry()
    a = add(reg, doi=None, url="https://ceur-ws.example/p.pdf", authors=["Patrice Lopez"])
    b = add(reg, title=TITLE.upper().replace("'", "\u2019") + ".", doi="10.5555/a", authors=["Lopez, P."], provider="semantic_scholar")
    assert a is b and a.metadata["doi"] == "10.5555/a" and a.metadata["cross_verified"]
    assert reg.has_url("https://doi.org/10.5555/a") and reg.has_url("https://ceur-ws.example/p.pdf")


def test_title_match_without_a_shared_author_is_not_cross_verified():
    reg = EvidenceRegistry()
    a = add(reg)
    add(reg, url="https://x.example/p", provider="semantic_scholar")
    assert len(reg.all()) == 1 and not a.metadata.get("cross_verified")


def test_papers_that_only_share_a_title_stay_separate():
    reg = EvidenceRegistry()
    add(reg, authors=["Ada Lovelace"])
    add(reg, url="https://x.example/p", authors=["Grace Hopper"])
    add(reg, title="Editorial", url="https://x.example/1")
    add(reg, title="Editorial", url="https://x.example/2")
    assert len(reg.all()) == 4


async def test_duplicate_paper_is_listed_and_scored_once(planned):  # noqa: F811
    abstract = "Prior art search and idea novelty assessment with technical feasibility and competitor discovery."
    one = [RawResult(TITLE, "https://doi.org/10.5555/a", abstract, {"doi": "10.5555/a", "authors": ["P. Lopez"]})]
    two = one + [RawResult(TITLE, "https://ceur-ws.example/p.pdf", abstract, {"doi": None, "authors": ["Patrice Lopez"]})]
    a, b = await pipe(papers=one).run(CONCEPT), await pipe(papers=two).run(CONCEPT)
    assert len(a.research) == len(b.research) == 1
    score = lambda r: next(s for s in r.scores if s.key == "research").value  # noqa: E731
    assert score(a) == score(b)


# ------------------------------------------------------------------ repositories


def repo(name, desc, topics=()):
    return RawResult(name, f"https://github.com/{name}", desc, {"full_name": name, "description": desc, "topics": list(topics), "stars": 5}, "verified")


BOT = repo("someone/crypto-ai-trading-bot", "Crypto liquidity detection & algorithmic trading bot. Order book analysis. Trading signals, "
           "quant research, market microstructure.", ["ai", "crypto", "open-source", "order-book"])
TRADING = repo("someone/trading-research", "AI-powered trading research platform. Test any idea on stocks and crypto with event studies, "
               "backtesting, and statistical validation.", ["edge-discovery", "fintech"])
VALIDATOR = repo("someone/startup-idea-validator", "Validates startup ideas through market research and competitor analysis.", ["startup-validation"])
LAB = repo("someone/idea-validator-lab", "Multi-agent lab: build a Shark Tank-style Startup Idea Validator.")


async def test_off_topic_repositories_are_dropped_and_relevant_ones_kept(planned, caplog):  # noqa: F811
    farm = repo("someone/agrimarket", "Artificial intelligence for farm market prices: market intelligence.")
    with caplog.at_level(logging.INFO, logger="concept_desk.pipeline"):
        r = await pipe(github=[BOT, TRADING, VALIDATOR, LAB, farm]).run(CONCEPT)
    assert {x.full_name for x in r.open_source} == {"someone/startup-idea-validator", "someone/idea-validator-lab"}
    assert "crypto-ai-trading-bot" in caplog.text
    assert any("3 GitHub repositories were left out" in n for n in r.limitations.notes)
