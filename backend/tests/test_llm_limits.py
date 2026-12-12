"""Output limits, truncation, incomplete answers, request-size checks and optional model settings.

Mocked at the HTTP level; nothing reaches the network.
"""

import json

import httpx
import pytest
import respx
from pydantic import ValidationError

from app.llm import providers as prov
from app.llm.client import get_llm
from app.llm.prompts import LLMInterpretationV2, LLMSynthesisV2

from .test_llm_providers import GEMINI_FAST, GEMINI_STRONG, KEYS, ask, gemini_ok, keys, naps, openai_ok, use  # noqa: F401


def gemini_cut():
    return httpx.Response(200, json={
        "candidates": [{"content": {"parts": [{"text": '{"word": "gem'}]}, "finishReason": "MAX_TOKENS"}],
        "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 4096, "totalTokenCount": 4106}})


@respx.mock
async def test_a_truncated_answer_moves_on_without_a_repair_retry_and_its_tokens_count(keys, naps):
    g = respx.post(GEMINI_FAST).mock(return_value=gemini_cut())
    q = respx.post(prov.GROQ_URL).mock(return_value=openai_ok({"word": "groq"}))
    llm = get_llm()
    assert (await ask(llm)).word == "groq"
    assert g.call_count == 1 and q.call_count == 1  # asking again would be cut off again
    first = llm.generation().calls[0]
    assert first.outcome == "failed" and "cut off" in first.reason and first.output_tokens == 4096


@respx.mock
async def test_openai_style_length_finish_is_truncation(keys, naps):
    respx.post(GEMINI_FAST).mock(return_value=httpx.Response(503))
    cut = httpx.Response(200, json={"choices": [{"message": {"content": '{"wo'}, "finish_reason": "length"}],
                                    "usage": {"prompt_tokens": 20, "completion_tokens": 900, "total_tokens": 920}})
    q = respx.post(prov.GROQ_URL).mock(return_value=cut)
    respx.post(prov.OPENROUTER_URL).mock(return_value=openai_ok({"word": "openrouter"}))
    assert (await ask(get_llm())).word == "openrouter"
    assert q.call_count == 1


@respx.mock
async def test_each_task_sends_its_output_cap_and_a_low_thinking_level(keys, naps):
    g = respx.post(GEMINI_STRONG).mock(return_value=gemini_ok())
    await ask(get_llm(), task="synthesise")
    body = json.loads(g.calls[0].request.content)["generationConfig"]
    assert body["maxOutputTokens"] == 8192 and body["thinkingConfig"] == {"thinkingLevel": "low"}


@respx.mock
async def test_a_refused_optional_setting_is_dropped_once(keys, naps):
    g = respx.post(GEMINI_FAST).mock(side_effect=[
        httpx.Response(400, json={"error": {"code": 400, "message": "Unknown field thinkingLevel", "status": "INVALID_ARGUMENT"}}), gemini_ok()])
    assert (await ask(get_llm())).word == "gemini"
    assert "thinkingConfig" in json.loads(g.calls[0].request.content)["generationConfig"]
    assert "thinkingConfig" not in json.loads(g.calls[1].request.content)["generationConfig"]


@respx.mock
async def test_openrouter_gets_low_reasoning_effort(use, naps):
    use(OPENROUTER_API_KEY=KEYS["OPENROUTER_API_KEY"])
    o = respx.post(prov.OPENROUTER_URL).mock(return_value=openai_ok({"word": "openrouter"}))
    await ask(get_llm(), task="synthesise")
    body = json.loads(o.calls[0].request.content)
    assert body["reasoning"] == {"effort": "low"} and body["max_tokens"] == 8192


@respx.mock
async def test_a_request_too_large_for_a_model_is_not_sent(use, naps):
    use(GROQ_API_KEY=KEYS["GROQ_API_KEY"], OPENROUTER_API_KEY=KEYS["OPENROUTER_API_KEY"])
    q = respx.post(prov.GROQ_URL).mock(return_value=openai_ok({"word": "groq"}))
    respx.post(prov.OPENROUTER_URL).mock(return_value=openai_ok({"word": "openrouter"}))
    llm = get_llm()
    assert (await ask(llm, task="synthesise", prompt="x" * 30_000)).word == "openrouter"
    assert q.call_count == 0
    skipped = llm.generation().calls[0]
    assert skipped.provider == "groq" and skipped.outcome == "skipped" and "too large" in skipped.reason and skipped.total_tokens == 0


@respx.mock
async def test_groq_output_cap_keeps_the_request_inside_its_limit(use, naps):
    use(GROQ_API_KEY=KEYS["GROQ_API_KEY"])
    q = respx.post(prov.GROQ_URL).mock(return_value=openai_ok({"word": "groq"}))
    await ask(get_llm(), task="understand", prompt="x" * 9_000)
    sent = json.loads(q.calls[0].request.content)
    assert sent["max_tokens"] < 8000 - 9_000 / 3.2 + 1


# ------------------------------------------------------------------ incomplete V2 answers


def test_an_interpretation_without_overlap_ratings_is_incomplete():
    """Found live: a model left the overlap ratings out. They are required (null allowed), so the answer is repaired or the next model asked."""
    paper = {"source_id": "S1", "relationship": "direct", "explanation": "x"}
    base = {"competitors": [], "repositories": [], "needs": [], "irrelevant_web": []}
    with pytest.raises(ValidationError):
        LLMInterpretationV2.model_validate({**base, "papers": [paper]})
    ok = LLMInterpretationV2.model_validate({**base, "papers": [{**paper, "overlap": None, "covers": []}]})
    assert ok.papers[0].overlap is None


def test_a_synthesis_without_the_assessment_field_is_incomplete():
    from tests.v2_standins import v2_model
    import gzip
    from pathlib import Path
    data = json.loads(gzip.decompress((Path(__file__).parent / "fixtures" / "five_reports_20261212.json.gz").read_bytes()))
    answer = v2_model("gcace", data["gcace"]["model"])["LLMSynthesisV2"]
    LLMSynthesisV2.model_validate(answer)
    with pytest.raises(ValidationError):
        LLMSynthesisV2.model_validate({k: v for k, v in answer.items() if k != "assessment"})
    broken = json.loads(json.dumps(answer))
    del broken["assessment"]["novelty"][0]["src"]
    with pytest.raises(ValidationError):
        LLMSynthesisV2.model_validate(broken)


def test_the_compact_assessment_is_small():
    """3-5k scoring output tokens is the target. The assessment part must stay a small share of it."""
    from tests.v2_standins import v2_model
    import gzip
    from pathlib import Path
    data = json.loads(gzip.decompress((Path(__file__).parent / "fixtures" / "five_reports_20261212.json.gz").read_bytes()))
    for key in data:
        text = json.dumps(v2_model(key, data[key]["model"])["LLMSynthesisV2"]["assessment"])
        assert len(text) / 4 < 1800, key  # about 21 criteria, roughly 80 tokens each at most
