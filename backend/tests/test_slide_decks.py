"""Slide decks exported as PDF are read as slides: the idea, not the agenda, branding, team or captions."""

from __future__ import annotations

import pytest

from app.uploads import draft as drafting
from app.uploads import slides
from app.uploads.ocr import find_tesseract
from tests import deck_factory as decks
from tests import pdf_factory as pf
from tests.test_pdf_upload import client, fake_ocr, post_pdf  # noqa: F401  (fixtures)


def _draft(client, data):
    r = post_pdf(client, data)
    assert r.status_code == 200, r.text
    d = r.json()["draft"]
    return {k: v["value"] for k, v in d["fields"].items()}, d


def _everywhere(fields):
    return "\n".join(v for k, v in fields.items())


def test_college_project_deck(client, fake_ocr):
    f, d = _draft(client, decks.college_project_deck())
    assert f["title"] == decks.COLLEGE_TITLE
    assert f["problem"].startswith("Hostel bins mix wet and dry waste; 68% of collected waste is unsorted")
    assert "3 hours per day" in f["problem"]
    sol = f["solution"]
    assert "Route each item to the right chamber automatically" in sol  # objectives
    assert "Diagram on slide 5 (Proposed System Architecture)" in sol and "ESP32 controller" in sol and "Servo flap" in sol
    assert "Inductive proximity sensor flags metal" in sol  # methodology
    for bad in ("Agenda", "Introduction", "Problem Statement", "Thank You", "Questions?"):  # agenda and closing slides
        assert bad not in sol and bad not in f["description"]
    assert f["description"].startswith(decks.COLLEGE_TITLE + ": Detect wet, dry and metal waste")
    every = _everywhere(f)
    for private in ("Team 14", "A. Rao", "Dr. S. Iyer", "Final Year Project Review"):  # names and course lines stay out
        assert private not in every
    assert "Northwind University" not in every and "UCL" not in every.replace(decks.COLLEGE_TITLE, "")
    assert "Table on slide 7 (Results)" in f["pdf_notes"] and "Wet 150 94%" in f["pdf_notes"]
    assert "Conclusion and Future Work" in f["pdf_notes"] and "Rs 2,400" in f["pdf_notes"]
    assert any("slide 2 (Agenda)" in x and "slide 9 (Thank You)" in x for x in d["flags"])
    assert any("slide deck of 9 slides" in x for x in d["flags"])


def test_startup_pitch_deck(client, fake_ocr):
    f, d = _draft(client, decks.startup_pitch_deck())
    assert f["title"] == decks.PITCH_TITLE
    assert f["problem"].startswith("240 million students study after dark")
    assert f["solution"].startswith("Schools rent solar lanterns to students for 10 cents a night")
    assert f["description"].startswith(decks.PITCH_TITLE + ": Schools rent solar lanterns")
    notes = f["pdf_notes"]
    assert "Chart on slide 4 (Market Size)" in notes and "4.2B" in notes and "IEA access report 2025" in notes
    for slide in ("Business Model", "Traction", "The Ask"):  # context from every slide is kept
        assert f"— {slide}]" in notes
    assert "Seed round" not in _everywhere(f) and "Confidential" not in _everywhere(f)


def test_diagram_deck(client, fake_ocr):
    f, d = _draft(client, decks.diagram_deck())
    assert f["title"] == decks.DIAGRAM_TITLE
    sol = f["solution"]
    assert "Diagram on slide 2 (Pipeline)" in sol and "TinyML detector" in sol and "LoRa uplink" in sol
    assert "Diagram on slide 3 (Decision flow)" in sol and "Animal detected?" in sol
    assert "Chart on slide 4 (Battery life)" in f["pdf_notes"] and "96 d" in f["pdf_notes"]
    assert any("diagram or chart (2, 3, 4)" in x for x in d["flags"])
    assert "WildEdge Lab" not in _everywhere(f)


@pytest.mark.skipif(find_tesseract(None) is None, reason="needs Tesseract OCR")
def test_scanned_deck_with_real_ocr(client):
    f, d = _draft(client, decks.scanned_deck())
    assert f["title"] == decks.COLLEGE_TITLE
    assert "68% of hostel waste is unsorted" in f["problem"]
    assert "ESP32 routes items to 3 chambers" in f["solution"]


def test_documents_are_not_read_as_decks():
    import pypdfium2 as pdfium

    for make in (pf.research_pdf, pf.business_plan_pdf, pf.mixed_pdf):
        doc = pdfium.PdfDocument(make())
        pages = [{"page": i + 1, "text": doc[i].get_textpage().get_text_range()} for i in range(len(doc))]
        assert not slides.is_deck(pages), make.__name__


def test_the_ai_draft_is_told_it_is_reading_slides():
    pages = [{"page": 1, "text": "Lumen\nSeed round"}, {"page": 2, "text": "The Problem\n• Dark"}, {"page": 3, "text": "Our Solution\n• Lanterns"}]
    prompt, _, _ = drafting.build_prompt(pages, [], [], 10_000)
    assert prompt.startswith("This DOCUMENT is a slide deck of 3 slides")
    assert "slide deck" in drafting.DRAFT_SYSTEM and "agenda" in drafting.DRAFT_SYSTEM
