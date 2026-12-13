"""Quick Brief and the two PDF views: built from the saved report by fixed rules, with no AI call and no search."""

from __future__ import annotations

import io
import json
from pathlib import Path

import httpx
import pypdfium2 as pdfium
import pytest

from app.report.brief import build_brief, with_brief
from app.report.pdf import render_pdf
from app.schemas import Claim, Report
from tests.test_api import DESK, IDEA, client, wait_done  # noqa: F401  (client is a fixture)

ROOT = Path(__file__).resolve().parents[1]
DEMO = Report.model_validate(json.loads((ROOT / "app" / "assets" / "demo-report.json").read_text(encoding="utf-8")))


def pages(pdf: bytes) -> int:
    return len(pdfium.PdfDocument(io.BytesIO(pdf)))


def test_the_brief_answers_the_reader_questions_without_scores():
    b = build_brief(DEMO)
    assert b.conclusion and b.similar and b.differentiation and b.feasibility and b.challenge
    assert 1 <= len(b.closest) <= 3 and b.closest[0].name == "LeafLens" and b.closest[0].closeness == "direct competitor"
    assert 3 <= len(b.next_steps) <= 5 and all(s.kind == "action" for s in b.next_steps)
    assert len({s.text for s in b.next_steps}) == len(b.next_steps)
    assert not any(s.text.startswith(("Do not", "Never")) for s in b.next_steps)  # cautions are not steps
    text = b.model_dump_json()
    assert "/100" not in text and "probability" not in text.lower()
    assert "S1" in {i for x in [b.similar, b.differentiation] for i in x.source_ids}  # citations kept inline


def test_the_brief_is_the_same_every_time():
    assert build_brief(DEMO) == build_brief(DEMO)
    assert build_brief(DEMO).model_dump_json() == build_brief(Report.model_validate(DEMO.model_dump(mode="json"))).model_dump_json()


def test_the_brief_marks_what_kind_of_statement_each_line_is():
    r = DEMO.model_copy(deep=True)
    r.final_assessment = [Claim(text="Decision: pilot first.", label="INFERRED"),
                          Claim(text="From your submission: Unresolved question: will owners keep a journal?", label="UNVERIFIED"),
                          Claim(text="Assumption: owners photograph plants weekly.", label="UNVERIFIED")]
    b = build_brief(r)
    assert b.conclusion[0].text == "Pilot first." and b.conclusion[0].kind == "inference"
    assert b.challenge.text == "Will owners keep a journal?" and b.challenge.kind == "missing"


def test_category_decides_what_comes_first():
    research = DEMO.model_copy(deep=True)
    research.idea = research.idea.model_copy(update={"category": "research"})
    hardware = DEMO.model_copy(deep=True)
    hardware.idea = hardware.idea.model_copy(update={"category": "hardware"})
    br, bh, bc = build_brief(research), build_brief(hardware), build_brief(DEMO)
    assert (br.lens, bh.lens, bc.lens) == ("research", "hardware", "commercial")
    # Research ideas start their steps from the originality part, hardware from feasibility.
    q = {s.key: s for s in DEMO.sections}
    assert br.next_steps[0].text == q["originality"].recommendations[0]
    assert bh.next_steps[0].text == q["feasibility"].recommendations[0]


def test_an_older_report_without_written_sections_still_gets_a_brief():
    old = DEMO.model_copy(deep=True)
    old.sections = []
    b = build_brief(old)
    assert b.from_older_fields and b.conclusion and b.similar and b.closest
    assert 3 <= len(b.next_steps) <= 5
    assert any("older fields" in n for n in b.coverage_notes)
    pdf = render_pdf(with_brief(old), view="brief")
    assert pdf[:4] == b"%PDF"


def test_brief_pdf_is_short_and_the_deep_pdf_keeps_everything():
    brief, deep = render_pdf(with_brief(DEMO), view="brief"), render_pdf(DEMO, view="deep")
    assert 1 <= pages(brief) <= 2 < pages(deep)
    assert render_pdf(DEMO) == deep or pages(render_pdf(DEMO)) == pages(deep)  # deep is the default


def test_the_example_page_brief_is_up_to_date():
    from scripts.write_demo_brief import OUT, brief_json
    assert OUT.read_text(encoding="utf-8") == brief_json(), "run backend/scripts/write_demo_brief.py"


def test_reading_and_exporting_make_no_ai_call_and_no_search(client, monkeypatch):  # noqa: F811
    from app.llm.client import LLMClient
    from app.report.exports import exports
    from app.routers import analyses

    aid = client.post("/api/analyses", json=IDEA, headers=DESK).json()["id"]
    assert wait_done(client, aid)["status"] == "completed"

    def forbidden(*a, **k):
        raise AssertionError("no AI call or outside request may happen when a saved report is read or exported")

    monkeypatch.setattr(LLMClient, "generate", forbidden)
    monkeypatch.setattr(httpx.AsyncClient, "send", forbidden)
    monkeypatch.setattr(analyses, "pipeline_factory", forbidden)
    renders = exports.renders

    got = client.get(f"/api/analyses/{aid}", headers=DESK).json()["report"]
    assert got["brief"]["next_steps"] and got["brief"]["conclusion"]
    brief = client.get(f"/api/analyses/{aid}/pdf?view=brief", headers=DESK)
    deep = client.get(f"/api/analyses/{aid}/pdf?view=deep", headers=DESK)
    again = client.get(f"/api/analyses/{aid}/pdf?view=brief", headers=DESK)
    assert brief.status_code == deep.status_code == 200 and brief.content != deep.content
    assert again.content == brief.content and exports.renders == renders + 2  # cached per view
    assert "brief.pdf" in brief.headers["content-disposition"] and "brief" not in deep.headers["content-disposition"]
    assert client.get(f"/api/analyses/{aid}/pdf?view=other", headers=DESK).status_code == 422
    # The brief is never stored: the saved report is unchanged.
    from app.db import Analysis, session_scope
    with session_scope() as db:
        assert "brief" not in (db.get(Analysis, aid).report or {}) or db.get(Analysis, aid).report.get("brief") is None


def test_demo_serves_its_brief_and_both_pdfs(client):  # noqa: F811
    assert client.get("/api/demo/report").json()["brief"]["closest"][0]["name"] == "LeafLens"
    brief, deep = client.get("/api/demo/report/pdf?view=brief"), client.get("/api/demo/report/pdf")
    assert brief.content[:4] == deep.content[:4] == b"%PDF" and pages(brief.content) <= 2 < pages(deep.content)
    assert "demo-brief" in brief.headers["content-disposition"]
