"""The five benchmark ideas, replayed offline from a recorded run of 11 Dec 2026.

Searches and model answers are recordings, so nothing here touches the network. The rules
asserted are the ones the 11 Dec audit found broken.
"""

import gzip
import json
from pathlib import Path

import pytest

from app.research.adapters.base import Adapter, RawResult
from app.research.claims import DOCUMENTED, HYPOTHESIS, OPPORTUNITY
from app.research.evidence import is_absence
from app.research.fakes import FakeLLM
from app.research.pipeline import ResearchPipeline
from app.schemas import IdeaIn

DATA = json.loads(gzip.decompress((Path(__file__).parent / "fixtures" / "five_ideas.json.gz").read_bytes()))
TYPES = {"1_todo": "software", "2_vet": "software", "3_rain": "research", "4_helmet": "hardware", "5_compost": "service"}
SOFTWARE_STACK = ("react", "node.js", "postgres", "fastapi", "vercel")


class Replay(Adapter):
    def __init__(self, provider, source_type, searches):
        self.provider, self.label, self.source_type, self._searches = provider, provider, source_type, searches

    async def search(self, client, query, limit):
        return [RawResult(r["title"], r["url"], r["excerpt"], dict(r["metadata"]), r["verification"]) for r in self._searches.get(query, [])]


async def run(key, fail=(), synthesis=None):
    d = DATA[key]
    model = {**d["model"], **({"LLMSynthesis": {**d["model"]["LLMSynthesis"], **synthesis}} if synthesis else {})}
    ads = [Replay("tavily", "web", d["search"].get("tavily", {})), Replay("github", "github", d["search"].get("github", {})),
           Replay("openalex", "paper", d["search"].get("openalex", {})), Replay("semantic_scholar", "paper", d["search"].get("semantic_scholar", {}))]
    return await ResearchPipeline(adapters=ads, llm=FakeLLM(model, fail=set(fail)), verify_urls=False).run(IdeaIn(**d["idea"]))


@pytest.fixture(params=sorted(TYPES))
def key(request):
    return request.param


async def test_absence_is_never_presented_as_fact(key):
    r = await run(key)
    claims = [*r.executive_summary, *r.problem_audience, *r.gaps, *r.final_assessment, r.novelty.statement, *(d.rationale for d in r.differentiation)]
    for c in claims:
        if is_absence(c.text) and not c.text.startswith(DOCUMENTED):
            assert c.label in ("UNVERIFIED", "NOT_FOUND"), c.text


async def test_every_gap_says_what_kind_it_is(key):
    for c in (await run(key)).gaps:
        assert c.text.startswith((DOCUMENTED, OPPORTUNITY, HYPOTHESIS)), c.text
        if c.text.startswith(DOCUMENTED):
            assert c.label == "VERIFIED" and c.source_ids
        if c.text.startswith(HYPOTHESIS):
            assert c.label == "UNVERIFIED" and "How to test:" in c.text


async def test_scores_use_five_levels_and_admit_ignorance(key):
    r = await run(key)
    s = {x.key: x for x in r.scores}
    assert all(x.value in (None, 10, 30, 50, 70, 90) for x in r.scores)
    if not any(c.text.startswith(DOCUMENTED) for c in r.gaps):
        assert s["opportunity"].value is None
    if not r.competitors and TYPES[key] != "research":
        assert s["similarity"].value is None and s["differentiation"].value is None


async def test_idea_type(key):
    assert (await run(key)).profile.idea_type == TYPES[key]


async def test_templates_suit_the_idea(key):
    """Without a model the advice still fits the kind of idea."""
    r = await run(key, fail={"LLMSynthesis"})
    text = " ".join([*(s.choice for s in r.stack), *r.mvp.architecture, *r.mvp.features]).lower()
    assert any(w in text for w in SOFTWARE_STACK) == (TYPES[key] == "software")


async def test_every_source_and_competitor_is_real(key):
    r = await run(key)
    recorded = {x["url"] for qs in DATA[key]["search"].values() for xs in qs.values() for x in xs}
    ids = {s.id for s in r.sources}
    assert {s.url for s in r.sources} <= recorded
    assert all(set(c.source_ids) <= ids for c in r.competitors)
    assert all(p.source_id in ids for p in r.research) and all(x.source_id in ids for x in r.open_source)


async def test_a_false_absence_claim_is_removed():
    """The audit's worst case: "nobody offers reminders" beside three products that do."""
    claim = {"text": "Automated reminders are not mentioned in any of the surveyed competitors.", "label": "VERIFIED", "source_ids": [], "quote": ""}
    r = await run("1_todo", synthesis={"executive_summary": [claim], "final_assessment": [claim], "gaps": [{**claim, "how_to_test": "Ask."}]})
    everything = " ".join(c.text for c in [*r.executive_summary, *r.final_assessment, *r.gaps])
    assert "Automated reminders" not in everything


@pytest.mark.parametrize("key", sorted(DATA))
async def test_a_documented_need_always_has_an_independent_source(key):
    from app.research.provenance import origin
    r = await run(key)
    for g in r.gaps:
        if g.text.startswith("Documented need"):
            assert all(origin(next(s for s in r.sources if s.id == i)) == "independent" for i in g.source_ids)
