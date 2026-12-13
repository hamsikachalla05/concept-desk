"""Offline routing and aggregation regressions. No private submissions or network access."""
import json
from types import SimpleNamespace

import httpx
import pytest
import respx

from app.llm.budgets import Window
from app.llm.client import LLMError, get_llm
from app.llm.prompts import LLMInterpretationV2
from app.llm.providers import GROQ_URL, OPENROUTER_URL
from app.research import batching
from app.research.quality import verdicts
from .test_llm_providers import KEYS, ask, naps, openai_ok, use  # noqa: F401
from .test_qualitative import DATA, KEYS as IDEAS


@respx.mock
async def test_endpoint_busy_strong_model_eligible(use, naps):
    use(OPENROUTER_API_KEY=KEYS["OPENROUTER_API_KEY"])
    route = respx.post(OPENROUTER_URL).mock(side_effect=[
        httpx.Response(429, headers={"Retry-After": "20"}), openai_ok({"word": "ok"})])
    llm = get_llm()
    assert (await ask(llm, task="interpret")).word == "ok"
    names = [json.loads(c.request.content)["model"] for c in route.calls]
    assert len(set(names)) == 2 and all(n.endswith(":free") for n in names)


@respx.mock
async def test_shared_daily_quota_blocks_both_models(use, naps):
    use(OPENROUTER_API_KEY=KEYS["OPENROUTER_API_KEY"])
    route = respx.post(OPENROUTER_URL).mock(return_value=httpx.Response(
        429, json={"error": {"message": "daily quota exhausted"}}))
    with pytest.raises(LLMError):
        await ask(get_llm(), task="interpret")
    assert route.call_count == 1


@respx.mock
@pytest.mark.parametrize("limits", [{"context": 120}, {"completion": 40}, {"tpm": 100}])
async def test_unfit_model_is_never_contacted(limits, use):
    use(GROQ_API_KEY=KEYS["GROQ_API_KEY"],
        LLM_CAPABILITIES=json.dumps({"groq:openai/gpt-oss-20b": limits}))
    route = respx.post(GROQ_URL)
    with pytest.raises(LLMError):
        await ask(get_llm())
    assert not route.called


def test_rolling_reservation():
    window = Window()
    first = window.reserve("model", 8000, 6000)
    assert not window.reserve("model", 8000, 2001)
    window.settle(first, 1300)
    assert window.remaining("model", 8000) == 6700
    first.at -= 61
    assert window.remaining("model", 8000) == 8000


def recorded(key):
    out = LLMInterpretationV2.model_validate(DATA[key]["model"]["LLMInterpretationV2"])
    groups = {k: [(SimpleNamespace(id=i, type=k, title=i), {"id": i}) for i in sorted(ids)]
              for k, ids in verdicts(out).items()}
    return out, groups


class Recorded:
    def __init__(self, answer, fail=()):
        self.answer, self.fail, self.calls = answer, fail, []

    def remaining(self):
        return 120

    def fits_interpretation(self, *args):
        return True

    async def generate(self, system, prompt, model, *, task, evidence):
        self.calls.append((model, evidence))
        if model in self.fail:
            raise LLMError("unavailable")
        if model == LLMInterpretationV2:
            return self.answer
        return model.model_validate(self.answer.model_dump())


async def run(client, groups, batches):
    return await batching.interpret(client, {}, [], groups, lambda p: p, lambda group: [s.id for s in group], batches)


@pytest.mark.parametrize("key", IDEAS)
async def test_batch_and_whole_preserve_recorded_relationships(key):
    answer, groups = recorded(key)
    full = Recorded(answer)
    expected = await run(full, groups, [])
    assert len(full.calls) == 1
    split = Recorded(answer, {LLMInterpretationV2})
    actual = await run(split, groups, [])
    assert actual == expected
    assert set(verdicts(actual)) == set(groups)
    assert len(split.calls) <= 4


async def test_partial_failure_preserves_other_batches_and_retries_only_missing():
    answer, groups = recorded("concept")
    client = Recorded(answer, {LLMInterpretationV2, batching.PaperBatch})
    batches = []
    out = await run(client, groups, batches)
    assert out.competitors and not out.papers
    assert out.repositories == answer.repositories
    assert sum(model == batching.WebBatch for model, _ in client.calls) == 1
    assert sum(model == batching.PaperBatch for model, _ in client.calls) > 1
    assert all(not set(batch) & verdicts(answer)["paper"] for batch in batches)


async def test_complete_failure_does_not_invent_decisions():
    answer, groups = recorded("concept")
    with pytest.raises(LLMError):
        await run(Recorded(answer, {LLMInterpretationV2, *batching.SCHEMAS.values()}), groups, [])


def test_only_current_batch_ids_are_eligible():
    answer, groups = recorded("concept")
    out = LLMInterpretationV2(competitors=[], papers=[])
    first = groups["web"][0][0]
    assert batching.merge(out, answer, [first]) == {first.id}
    assert not out.papers and not out.repositories
    assert verdicts(out)["web"] == {first.id}


def test_a_need_quoted_from_a_paper_is_kept_when_batched():
    """The single-request path kept needs from any source; the batched merge must too (the demo's documented need is a paper)."""
    from types import SimpleNamespace
    from app.llm.prompts import LLMInterpretationV2, LLMNeed
    from app.research.batching import merge
    group = [SimpleNamespace(id="S1", type="web"), SimpleNamespace(id="S2", type="paper")]
    result = LLMInterpretationV2(competitors=[], papers=[], repositories=[], needs=[], irrelevant_web=[])
    response = LLMInterpretationV2(competitors=[], papers=[], repositories=[], irrelevant_web=[],
                                   needs=[LLMNeed(source_id="S2", quote="owners struggle", meaning="m"),
                                          LLMNeed(source_id="S9", quote="not in this group", meaning="m")])
    merge(result, response, group)
    assert [n.source_id for n in result.needs] == ["S2"]
