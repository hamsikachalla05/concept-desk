from copy import deepcopy
import pytest

from app.llm.prompts import LLMSynthesisQ
from app.research import quality
from app.research.fakes import FakeLLM
from app.schemas import Report
from .test_qualitative import DATA, KEYS, replay


@pytest.mark.parametrize("key", KEYS)
async def test_recorded_coverage_and_history(key, monkeypatch):
    r = await replay(key, "qualitative", monkeypatch)
    assert set(r.quality.interpreted) <= set(r.quality.candidates)
    assert r.quality.batches and not r.feasibility.complexity and not r.scores
    assert all("Scores are rough" not in n for n in r.limitations.notes)
    assert Report.model_validate(r.model_dump(exclude={"quality"})).quality is None
    if len(r.quality.interpreted) < len(r.quality.candidates):
        assert r.quality.status != "fully_ai"


async def test_skinlayer_empty_fields_repaired_without_rewriting_other_content():
    # Same omissions as the saved private run, using only public benchmark material.
    raw = deepcopy(DATA["concept"]["model"]["LLMSynthesisQ"])
    keys = ("mvp_summary", "mvp_features", "mvp_out_of_scope", "mvp_architecture", "feasibility_factors")
    patch = {k: raw.pop(k) for k in keys}
    out = LLMSynthesisQ.model_validate(raw)
    before = out.model_dump()
    ok, missing = await quality.repair(FakeLLM({"SectionRepair": patch}), out, {}, "", [])
    assert set(ok) == set(keys) and not missing
    assert all(v == before[k] for k, v in out.model_dump().items() if k not in keys)


async def test_failed_repair_and_partial_synthesis():
    raw = deepcopy(DATA["concept"]["model"]["LLMSynthesisQ"])
    raw["sections"].pop("potential")
    raw["mvp_features"] = ["  "]
    out = LLMSynthesisQ.model_validate(raw)
    ok, missing = await quality.repair(FakeLLM({}), out, {}, "", [])
    assert not ok and {"mvp_features", "potential"} <= set(missing)


@pytest.mark.parametrize("mode,ids,missing,status", [
    ("live", {"S1","S2"}, [], "fully_ai"), ("live", {"S1"}, [], "partial"),
    ("live", {"S1","S2"}, ["mvp_summary"], "partial"),
    ("live", set(), [], "degraded"), ("evidence_only", {"S1"}, [], "evidence_only")])
def test_status(mode, ids, missing, status):
    q, _ = quality.describe(mode, {"S1","S2"}, ids, [], missing, [])
    assert q.status == status
