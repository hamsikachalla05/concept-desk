"""Phase D regression controls. No live requests or generated evidence."""
import pytest

from app.llm.prompts import LLMSynthesisQ
from app.research import quality, relevance
from .test_qualitative import DATA, KEYS, replay


# Hand-labelled before calibration. Negative rows are test mutations, never research evidence.
# A positive means the source states this, not that a vendor proved the claim.
CASES = [
    ("peak", "S25", "direct", "Sentinel-2 satellite images", True),
    ("peak", "S25", "paraphrase", "PyTorch UNet implementation for water segmentation in Sentinel-2 images.", True),
    ("peak", "S25", "number", "PyTorch implementation for segmenting water in Sentinel-3 satellite images.", False),
    ("peak", "S25", "partial", "The model segments water and issues flood alerts.", False),
    ("peak", "S48", "direct", "Drawing on 5.4 billion simulations.", True),
    ("peak", "S48", "number", "Drawing on 5.5 billion simulations.", False),
    ("peak", "S6", "additional", "Requires cloud-free conditions for every alert.", False),
    ("concept", "S42", "paraphrase", "Combines LLM reasoning with business and financial analytics.", True),
    ("concept", "S42", "negation", "The framework does not combine LLM reasoning with business and financial analytics.", False),
    ("concept", "S21", "direct", "Real-time competitor monitoring", True),
    ("concept", "S21", "additional", "Real-time competitor monitoring with guaranteed accuracy.", False),
    ("foodwaste", "S21", "vendor", "Predict turnout, plan kitchen quantities and reduce food waste with automated forecasting.", True),
    ("foodwaste", "S21", "vendor", "Independently proven to reduce food waste with automated forecasting.", False),
    ("foodwaste", "S21", "contradiction", "Increase food waste with automated forecasting.", False),
    ("foodwaste", "S21", "paraphrase", "Forecast turnout and plan kitchen quantities.", True),
    ("foodwaste", "S21", "partial", "Plan kitchen quantities and optimise delivery routes.", False),
    ("foodwaste", "S49", "direct", "Campus dining operations", True),
    ("gcace", "S23", "paraphrase", "Package implementing doubly robust estimation algorithms.", True),
    ("gcace", "S22", "additional", "Statistical toolkit for scientific discovery with automatic drift detection.", False),
    ("velnora", "S31", "paraphrase", "Web application for matching mentors with mentees in incubator programs.", True),
    ("velnora", "S31", "partial", "The system handles user registration, profile creation and session scheduling with payments.", False),
    ("velnora", "S31", "negation", "The system never handles user registration.", False),
    ("velnora", "S42", "vendor", "Grow your small business with advice from expert mentors.", True),
    ("velnora", "S42", "additional", "Mentors guarantee business growth within 30 days.", False),
]


@pytest.mark.parametrize("key", KEYS)
async def test_claim_calibration(key, monkeypatch):
    report = await replay(key, "qualitative", monkeypatch)
    sources = {s.id: s for s in report.sources}
    for domain, sid, category, text, supported in CASES:
        if domain == key:
            assert relevance.support(text, relevance.witnesses(sources[sid])) is supported, (sid, category, text)


async def test_directory_leads_do_not_become_confirmed_competitors(monkeypatch):
    report = await replay("concept", "qualitative", monkeypatch)
    note = next(n for n in report.limitations.notes if n.startswith("Unconfirmed leads"))
    for name in ("Preuve AI", "DimeADozen", "ValidatorAI", "IdeaBuddy", "Rocket"):
        sid = "S21" if name == "Rocket" else "S17"
        assert f"{name} ({sid})" in note
        assert not any(c.name == name for c in report.competitors)
        assert sid in {s.id for s in report.sources}


def test_direction_and_uncertainty():
    assert not relevance.support("Reduces operating costs.", ["The system may reduce operating costs."])
    assert not relevance.support("Increase food waste.", ["Reduce food waste."])
    assert not relevance.support("The prototype reduced costs.", ["The prototype increased costs."])


def test_quality_note_distinguishes_scope():
    _, note = quality.describe("live", {"S1"}, {"S1"}, [], [], [])
    assert "Search coverage may be incomplete" in note and "not independently" in note


def test_section_repair_identifies_only_generic_action():
    out = LLMSynthesisQ.model_validate(DATA["concept"]["model"]["LLMSynthesisQ"])
    out.sections.potential.recommendations = ["Do more research.", "Build an MVP."]
    assert set(quality.missing_fields(out)) == {"potential"}
    out.sections.potential.recommendations = ["Compare each report's claimed competitors to an analyst-reviewed list."]
    assert not quality.missing_fields(out)



async def test_web_implementations_stay_distinct_from_products(monkeypatch):
    report = await replay("foodwaste", "qualitative", monkeypatch)
    note = next(n for n in report.limitations.notes if n.startswith("Possible implementation"))
    for sid in ("S1", "S19", "S22"):
        assert f"({sid})" in note
        assert all(sid not in product.source_ids for product in report.competitors)


def test_real_but_unrelated_quote_does_not_certify_paraphrase():
    from app.research import sections
    from .test_qualitative import _ck
    ck = _ck()
    ck.sources["S1"].excerpt = "exact words here. Predict daily meal demand."
    item = dict(source_id="S1", role="direct competitor", shows="Predict daily meal demand.", quote="exact words here")
    evidence = sections._evidence([item], ck, "comparison")[0]
    assert evidence.source_id == "S1" and evidence.support == "paraphrase"
    assert not evidence.quote and not evidence.quote_checked


def test_reduce_repetition_without_losing_distinct_citations():
    from app.research import sections
    from .test_qualitative import _ck
    ck = _ck()
    once = "Demand changes with weather (S1)."
    other = "Demand changes with weather (S2)."
    assert sections._clean_text(f"{once} {once} {other}", ck, "summary") == f"{once} {other}"
