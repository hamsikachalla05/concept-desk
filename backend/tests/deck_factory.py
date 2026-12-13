"""Offline PDF fixtures shaped like real uploads, for the stability audit and the ingestion tests.

Each builder returns PDF bytes. They reproduce the layouts that break text-first extraction:
16:9 slides with institutional branding on every page, title slides, agenda slides, bullets,
diagrams drawn as shapes, charts, tables, scanned (image-only) slides and mixed pages.
Built with reportlab and Pillow only (already dependencies). No real person's work is copied.
"""

from __future__ import annotations

import io

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

SW, SH = 960, 540  # a 16:9 slide in points


def _brand(c, n: int, total: int, org: str, footer: str) -> None:
    c.setFillColor(colors.HexColor("#1d3a6e"))
    c.rect(0, SH - 34, SW, 34, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(24, SH - 23, org)
    c.setFillColor(colors.grey)
    c.setFont("Helvetica", 9)
    c.drawString(24, 14, footer)
    c.drawRightString(SW - 24, 14, f"{n} / {total}")


def _title(c, text: str, y: float = SH - 90, size: int = 30) -> None:
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", size)
    c.drawString(48, y, text)


def _bullets(c, items: list[tuple[int, str]], y: float = SH - 140) -> float:
    for level, text in items:
        c.setFont("Helvetica", 17 if level == 0 else 14)
        c.setFillColor(colors.black)
        x = 64 + 28 * level
        c.drawString(x, y, ("• " if level == 0 else "– ") + text)
        y -= 30 if level == 0 else 24
    return y


def _box(c, x, y, w, h, label: str) -> None:
    c.setStrokeColor(colors.HexColor("#1d3a6e"))
    c.setFillColor(colors.HexColor("#e8eef8"))
    c.roundRect(x, y, w, h, 8, fill=1, stroke=1)
    c.setFillColor(colors.black)
    c.setFont("Helvetica", 12)
    c.drawCentredString(x + w / 2, y + h / 2 - 4, label)


def _arrow(c, x1, y1, x2, y2) -> None:
    c.setStrokeColor(colors.black)
    c.line(x1, y1, x2, y2)
    c.line(x2, y2, x2 - 8, y2 + 5)
    c.line(x2, y2, x2 - 8, y2 - 5)


def _bars(c, x, y, values: list[tuple[str, float]], unit: str) -> None:
    top = max(v for _, v in values)
    for i, (label, v) in enumerate(values):
        h = 180 * v / top
        c.setFillColor(colors.HexColor("#3b6fb6"))
        c.rect(x + i * 90, y, 50, h, fill=1, stroke=0)
        c.setFillColor(colors.black)
        c.setFont("Helvetica", 11)
        c.drawCentredString(x + i * 90 + 25, y - 16, label)
        c.drawCentredString(x + i * 90 + 25, y + h + 6, f"{v:g}{unit}")


def _table(c, x, y, rows: list[list[str]]) -> None:
    for r, row in enumerate(rows):
        for k, cell in enumerate(row):
            c.setStrokeColor(colors.grey)
            c.rect(x + k * 170, y - r * 28, 170, 28, fill=0, stroke=1)
            c.setFont("Helvetica-Bold" if r == 0 else "Helvetica", 12)
            c.drawString(x + k * 170 + 8, y - r * 28 + 9, cell)


def _deck(slides, org: str, footer: str) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(SW, SH))
    for n, draw in enumerate(slides, 1):
        _brand(c, n, len(slides), org, footer)
        draw(c)
        c.showPage()
    c.save()
    return buf.getvalue()


COLLEGE_TITLE = "SmartBin: Sensor-Guided Waste Segregation for Campus Hostels"


def college_project_deck() -> bytes:
    """A final-year project review deck: university branding on every slide, agenda, architecture diagram, results table."""
    def s1(c):
        _title(c, COLLEGE_TITLE, SH - 200, 30)
        c.setFont("Helvetica", 16)
        c.drawString(48, SH - 240, "Final Year Project Review 2  |  Department of Computer Science")
        c.drawString(48, SH - 266, "Team 14: A. Rao, P. Singh, K. Menon  |  Guide: Dr. S. Iyer")

    def s2(c):
        _title(c, "Agenda")
        _bullets(c, [(0, "Introduction"), (0, "Problem Statement"), (0, "Objectives"), (0, "Proposed System"), (0, "Results"), (0, "Conclusion")])

    def s3(c):
        _title(c, "Problem Statement")
        _bullets(c, [(0, "Hostel bins mix wet and dry waste; 68% of collected waste is unsorted"),
                     (1, "Manual sorting by housekeeping staff takes 3 hours per day"),
                     (0, "Mixed waste cannot be composted and goes to landfill")])

    def s4(c):
        _title(c, "Objectives")
        _bullets(c, [(0, "Detect wet, dry and metal waste at the point of disposal"), (0, "Route each item to the right chamber automatically"),
                     (0, "Report fill levels to the hostel office")])

    def s5(c):
        _title(c, "Proposed System Architecture")
        _box(c, 60, 250, 150, 60, "Moisture sensor")
        _box(c, 60, 160, 150, 60, "Inductive sensor")
        _box(c, 300, 205, 170, 60, "ESP32 controller")
        _box(c, 560, 250, 170, 60, "Servo flap")
        _box(c, 560, 160, 170, 60, "MQTT dashboard")
        _arrow(c, 210, 280, 300, 240); _arrow(c, 210, 190, 300, 230); _arrow(c, 470, 240, 560, 280); _arrow(c, 470, 230, 560, 190)
        c.setFont("Helvetica-Oblique", 11)
        c.drawString(60, 120, "Figure 1: Block diagram of the SmartBin prototype")

    def s6(c):
        _title(c, "Methodology")
        _bullets(c, [(0, "Capacitive moisture reading classifies wet vs dry within 2 seconds"), (1, "Threshold calibrated on 400 labelled items"),
                     (0, "Inductive proximity sensor flags metal"), (0, "Servo-driven flap drops the item into one of three chambers")])

    def s7(c):
        _title(c, "Results")
        _table(c, 60, SH - 150, [["Waste type", "Items tested", "Accuracy"], ["Wet", "150", "94%"], ["Dry", "180", "89%"], ["Metal", "70", "97%"]])

    def s8(c):
        _title(c, "Conclusion and Future Work")
        _bullets(c, [(0, "Prototype sorts 92% of items correctly at a part cost of Rs 2,400"), (0, "Next: camera-based plastic detection")])

    def s9(c):
        _title(c, "Thank You", SH - 260, 40)
        c.setFont("Helvetica", 16)
        c.drawString(48, SH - 300, "Questions?")

    return _deck([s1, s2, s3, s4, s5, s6, s7, s8, s9], "UCL", "Northwind University  ·  Department of Computer Science")


PITCH_TITLE = "Lumen: Pay-per-Use Solar Lanterns for Off-Grid Schools"


def startup_pitch_deck() -> bytes:
    """A seed pitch deck: brand name on every slide, market chart, numbers, business model."""
    def s1(c):
        _title(c, PITCH_TITLE, SH - 210, 28)
        c.setFont("Helvetica", 16)
        c.drawString(48, SH - 250, "Seed round 2026")

    def s2(c):
        _title(c, "The Problem")
        _bullets(c, [(0, "240 million students study after dark without reliable light"), (0, "Kerosene lamps cost families $8 a month")])

    def s3(c):
        _title(c, "Our Solution")
        _bullets(c, [(0, "Schools rent solar lanterns to students for 10 cents a night"), (0, "Lanterns unlock by SMS code; no smartphone needed")])

    def s4(c):
        _title(c, "Market Size")
        _bars(c, 120, 120, [("TAM", 4.2), ("SAM", 1.1), ("SOM", 0.08)], "B")
        c.setFont("Helvetica", 11)
        c.drawString(480, 200, "Source: IEA access report 2025 (USD billions)")

    def s5(c):
        _title(c, "Business Model")
        _bullets(c, [(0, "Schools keep 30% of rental revenue"), (0, "Hardware cost recovered in 7 months"), (0, "Gross margin 58% at 5,000 lanterns")])

    def s6(c):
        _title(c, "Traction")
        _bullets(c, [(0, "Pilot in 12 schools in Kenya, 1,900 students"), (0, "91% of lanterns returned on time")])

    def s7(c):
        _title(c, "The Ask")
        _bullets(c, [(0, "Raising $600k to reach 150 schools"), (0, "Use of funds: 55% hardware, 25% field team, 20% software")])

    return _deck([s1, s2, s3, s4, s5, s6, s7], "LUMEN", "lumen.example  ·  Confidential")


DIAGRAM_TITLE = "Edge Inference Pipeline for Wildlife Camera Traps"


def diagram_deck() -> bytes:
    """Slides that are mostly diagrams with short labels, the hardest case for text extraction."""
    def s1(c):
        _title(c, DIAGRAM_TITLE, SH - 210, 28)

    def s2(c):
        _title(c, "Pipeline")
        for i, label in enumerate(["PIR trigger", "Capture", "TinyML detector", "Filter empty frames", "LoRa uplink"]):
            _box(c, 40 + i * 182, 230, 150, 60, label)
            if i:
                _arrow(c, 40 + i * 182 - 32, 260, 40 + i * 182, 260)

    def s3(c):
        _title(c, "Decision flow")
        _box(c, 380, 360, 200, 50, "Frame captured")
        _box(c, 380, 260, 200, 50, "Animal detected?")
        _box(c, 150, 150, 200, 50, "Discard (saves 80% power)")
        _box(c, 610, 150, 200, 50, "Send species + timestamp")
        _arrow(c, 480, 360, 480, 310); _arrow(c, 430, 260, 300, 200); _arrow(c, 530, 260, 660, 200)

    def s4(c):
        _title(c, "Battery life")
        _bars(c, 160, 120, [("Baseline", 21), ("Filtered", 96)], " d")

    return _deck([s1, s2, s3, s4], "WildEdge Lab", "WildEdge Lab · 2026")




def scanned_deck() -> bytes:
    """The college deck exported as pictures: no text layer at all."""
    lines = [
        [(COLLEGE_TITLE, 60, True), ("Final Year Project Review 2", 34, False)],
        [("Problem Statement", 54, True), ("- 68% of hostel waste is unsorted", 34, False), ("- Sorting takes 3 hours a day", 34, False)],
        [("Proposed Solution", 54, True), ("- Moisture + inductive sensors", 34, False), ("- ESP32 routes items to 3 chambers", 34, False)],
    ]
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(SW, SH))
    for page in lines:
        img = Image.new("RGB", (1600, 900), "white")
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, 1600, 56], fill=(29, 58, 110))
        try:
            head = ImageFont.truetype("arialbd.ttf", 30)
        except OSError:
            head = ImageFont.load_default()
        d.text((30, 12), "UCL", fill="white", font=head)
        y = 200
        for text, size, bold in page:
            try:
                font = ImageFont.truetype("arialbd.ttf" if bold else "arial.ttf", size if len(text) < 45 else 40)
            except OSError:
                font = ImageFont.load_default()
            d.text((80, y), text, fill="black", font=font)
            y += size + 40
        c.drawImage(ImageReader(img), 0, 0, SW, SH)
        c.showPage()
    c.save()
    return buf.getvalue()
