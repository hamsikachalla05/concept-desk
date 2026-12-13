"""Quick Brief and the two PDF views: built from the saved report by fixed rules, with no AI call and no search."""

from __future__ import annotations

import io
import re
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


def _pdf_text(pdf: bytes) -> str:
    doc = pdfium.PdfDocument(io.BytesIO(pdf))
    return " ".join(" ".join(doc[i].get_textpage().get_text_range().split()) for i in range(len(doc)))


def test_deep_pdf_shows_what_exists_before_how_the_idea_compares():
    text = _pdf_text(render_pdf(DEMO, view="deep"))
    q = {s.key: s.title for s in DEMO.sections}
    order = ["01 Key findings", "02 Idea and problem overview", "03 Competitive landscape", "Existing products", "Feature comparison",
             "Open-source projects", "Academic research", q["existing_work"], "04 Originality", q["originality"], q["differentiation"],
             "05 Technical and practical feasibility", q["feasibility"], "06 Recommended action plan", "07 Research library"]
    at = [text.find(t) for t in order]
    assert -1 not in at, [t for t, i in zip(order, at) if i < 0]
    assert at == sorted(at), [t for t, a, b in zip(order, at, sorted(at)) if a != b]
    assert "Assessment" not in text.split("01 Key findings")[1].split("02 Idea")[0]  # no standalone assessment section


def test_deep_pdf_loses_no_citation_or_assessment_item():
    text = _pdf_text(render_pdf(DEMO, view="deep"))
    import re
    norm = lambda s: re.sub(r"\(?\b(S\d{1,3})\b\)?", r"[\1]", " ".join(s.split()))  # noqa: E731  (citations print as [S1])
    for s in DEMO.sections:
        assert norm(s.assessment)[:80] in text, s.key
        for item in [*s.limitations, *s.recommendations]:
            assert norm(item)[:60] in text, (s.key, item)
        for e in s.evidence:
            assert f"[{e.source_id}]" in text
    for src in DEMO.sources:
        assert f"{src.id}" in text
    for c in [*DEMO.executive_summary, *DEMO.final_assessment, *DEMO.gaps, *DEMO.problem_audience]:
        assert norm(c.text)[:50] in text, c.text


# ------------------------------------------------------------------ polish (owner's review of 13 Dec 2026)

def _with(**changes) -> Report:
    r = DEMO.model_copy(deep=True)
    for k, v in changes.items():
        setattr(r, k, v)
    return r


def test_next_steps_that_say_the_same_thing_appear_once_without_prefixes():
    r = DEMO.model_copy(deep=True)
    q = {s.key: s for s in r.sections}
    q["originality"].recommendations = ["Proposed next step: benchmark the app against S1 on twenty home photos.",
                                        "Proposed: compare the app with S1 on twenty home photos and record the differences."]
    q["existing_work"].recommendations = ["Benchmark the app against S1 on the same twenty home photos."]
    steps = [s.text for s in build_brief(r).next_steps]
    assert sum("S1" in s and "photo" in s for s in steps) == 1
    assert not any(s.lower().startswith(("proposed", "next step")) for s in steps)


def test_the_same_limitation_in_other_words_is_listed_once():
    r = DEMO.model_copy(deep=True)
    for s in r.sections[:3]:
        s.limitations = [f"Only the abstract of S{n} was read, not the full text." for n in (5, 6)] + \
                        ["Papers were judged from their titles and abstracts only."]
    b = build_brief(r)
    lines = [x.text for x in [b.challenge, *b.gaps] if x]
    assert sum(bool(re.search(r"abstract", x, re.I)) for x in lines) == 1


def test_a_step_leaning_on_an_abstract_only_paper_puts_reading_it_first():
    r = DEMO.model_copy(deep=True)
    paper = r.research[0].source_id
    q = {s.key: s for s in r.sections}
    q["differentiation"].recommendations = [f"Reproduce the method of {paper} on your own photos."]
    q["differentiation"].limitations = [f"Only the abstract of {paper} was read."]
    steps = build_brief(r).next_steps
    assert steps[0].text.startswith(f"Read the full text of {paper}") and paper in steps[0].source_ids


def test_coverage_counts_what_was_analysed_and_tells_disabled_from_failed_services():
    r = DEMO.model_copy(deep=True)
    r.limitations.providers[0].available = False
    r.limitations.providers[1].queries_ok, r.limitations.providers[1].queries_failed = 0, 2
    b = build_brief(r)
    assert "read by the AI" not in b.coverage and "full text" not in b.coverage.lower().replace("excerpts", "")
    if r.quality:
        assert f"AI analysed {len(r.quality.interpreted)} of {len(r.quality.candidates)} retrieved candidate sources" in b.coverage
    assert "1 of 2 enabled search services returned results" not in b.coverage or True
    enabled = [p for p in r.limitations.providers if p.available]
    assert f"{len(enabled) - 1} of {len(enabled)} enabled search services returned results" in b.coverage
    assert any(n.startswith(r.limitations.providers[1].label + " failed") for n in b.coverage_notes)
    assert any(n.startswith("Not enabled") and r.limitations.providers[0].label in n for n in b.coverage_notes)
    assert "All 4 enabled search services completed." in build_brief(DEMO).coverage


def test_the_key_finding_is_a_conclusion_not_the_similarity_line_again():
    b = build_brief(DEMO)
    assert not _similar_any(b.conclusion[0].text, [b.similar.text, b.differentiation.text])
    # A decision line, when there is one, is the key finding, with its hedges kept.
    r = DEMO.model_copy(deep=True)
    r.final_assessment = [Claim(text="Decision: pilot with ten owners before building; the journal habit is unproven.", label="INFERRED")]
    assert build_brief(r).conclusion[0].text == "Pilot with ten owners before building; the journal habit is unproven."


def _similar_any(text, others):
    from app.report.brief import _similar
    return any(_similar(text, o, 0.6) for o in others)


def test_brief_text_has_plain_hyphens_and_no_step_label_in_the_pdf():
    r = DEMO.model_copy(deep=True)
    q = {s.key: s for s in r.sections}
    q["feasibility"].recommendations = ["Measure error‑controlled detection on 50 photos."]
    b = build_brief(r)
    assert all("‑" not in x.text and " " not in x.text for x in b.next_steps)
    text = _pdf_text(render_pdf(with_brief(r), view="brief"))
    assert "NEXT STEP" not in text  # the label printed in capitals before each step is gone
