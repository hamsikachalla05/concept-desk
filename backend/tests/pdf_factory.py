"""Test PDFs made on the fly with reportlab (already a dependency), so no binary fixtures are needed."""

from __future__ import annotations

import io

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

W, H = A4


def _font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # older Pillow
        return ImageFont.load_default()


def text_picture(lines: list[str], size=(1400, 600), font=44) -> Image.Image:
    """A screenshot-like picture of text, big enough for OCR."""
    im = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(im)
    y = 30
    for line in lines:
        d.text((30, y), line, fill="black", font=_font(font))
        y += int(font * 1.5)
    return im


def photo(size=(800, 500)) -> Image.Image:
    """A picture with no text: a gradient with shapes (a photo or a chart drawn as an image)."""
    im = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(im)
    for x in range(0, size[0], 4):
        d.line([(x, 0), (x, size[1])], fill=(x % 255, 120, 200 - x % 200))
    d.ellipse([200, 100, 500, 400], fill=(240, 200, 40))
    return im


def _text(c, lines: list[str], y: float = H - 72, size: int = 11) -> None:
    t = c.beginText(72, y)
    t.setFont("Helvetica", size)
    for line in lines:
        t.textLine(line)
    c.drawText(t)


def _chart(c, x=90, y=150, n=30) -> None:
    """A bar chart drawn with vector paths, with axes."""
    c.line(x, y, x + 12 * n, y)
    c.line(x, y, x, y + 220)
    for i in range(n):
        c.rect(x + 4 + i * 12, y, 8, 15 + (i * 37) % 200, fill=1)


def build(pages: list[dict], encrypt: str | None = None) -> bytes:
    """pages: dicts with optional keys text (list of lines), picture (PIL image), picture_box (x, y, w, h),
    chart (bool), logo (bool), scan (PIL image covering the page)."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4, encrypt=encrypt)
    logo = Image.new("RGB", (300, 120), (20, 40, 120))
    for p in pages:
        if p.get("scan") is not None:
            c.drawImage(ImageReader(p["scan"]), 0, 0, W, H)
        if p.get("logo"):
            c.drawImage(ImageReader(logo), W - 160, H - 60, 100, 40)
        if p.get("text"):
            _text(c, p["text"])
        if p.get("picture") is not None:
            x, y, w, h = p.get("picture_box", (72, 300, 450, 190))
            c.drawImage(ImageReader(p["picture"]), x, y, w, h)
        if p.get("chart"):
            _chart(c)
        c.showPage()
    c.save()
    return buf.getvalue()


IDEA_LINES = [
    "Lecture to Flashcards",
    "",
    "Problem: Students forget most of a lecture within a week, and rewriting notes takes hours.",
    "Audience: University students in lecture-heavy courses.",
    "Solution: Transcribe the recording, pick out key concepts and schedule spaced-repetition reviews.",
    "Technology: Python, Whisper, React Native.",
]


def text_pdf() -> bytes:
    return build([{"text": IDEA_LINES}])


def scanned_pdf() -> bytes:
    scan = text_picture(["Lecture to Flashcards", "Students forget most of a lecture", "within a week of hearing it."],
                        size=(1240, 1754), font=56)
    return build([{"scan": scan}])


def mixed_pdf() -> bytes:
    return build([
        {"text": IDEA_LINES, "logo": True,
         "picture": text_picture(["Revision plan", "Day 1 review all cards", "Day 3 review hard cards"])},
        {"text": ["Usage growth by week", "The chart below shows weekly active students in the pilot."], "logo": True, "chart": True},
        {"text": ["Prototype photo", "The picture below shows the first prototype."], "logo": True, "picture": photo()},
    ])


def blank_pdf(n: int = 1) -> bytes:
    return build([{} for _ in range(n)])


def pages_pdf(n: int) -> bytes:
    return build([{"text": [f"Page {i + 1} of the idea document. Students forget lectures quickly."]} for i in range(n)])
