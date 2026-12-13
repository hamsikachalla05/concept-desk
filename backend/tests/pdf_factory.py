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


# ------------------------------------------------------------------ academic and other real-world layouts


def _lines(c, x: float, y: float, lines: list[str], size: float = 10, font: str = "Helvetica", lead: float = 1.35) -> float:
    for ln in lines:
        c.setFont(font, size)
        c.drawString(x, y, ln)
        y -= size * lead
    return y


def _running(c, page: int, header: str = "NWU  |  Research proposal: quality engineering", footer: str = "Northwind University") -> None:
    c.setFont("Helvetica", 8)
    c.drawString(72, H - 40, header)
    c.drawString(72, 30, footer)
    c.drawRightString(W - 72, 30, str(page))


def research_pdf() -> bytes:
    """A GCACE-like research proposal: running header and footer with an institution, a control chart
    whose labels (UCL, CL, LCL) are drawn before the title, a label line, a big title, a subtitle, a
    project acronym, authors, a figure caption, an abstract, a two-column body with maths, citations
    and a reference list."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    # page 1
    _running(c, 1)
    c.setFont("Helvetica", 7)  # a little control chart drawn first, with its limit labels
    for lab, y in (("UCL", H - 70), ("CL", H - 85), ("LCL", H - 100)):
        c.line(W - 230, y, W - 90, y)
        c.drawString(W - 80, y - 2, lab)
    _lines(c, 72, H - 130, ["RESEARCH PROPOSAL · AI QUALITY ENGINEERING"], 9)
    _lines(c, 72, H - 165, ["Scoring with a Shifting Scale"], 24, "Helvetica-Bold")
    _lines(c, 72, H - 192, ["Process Monitoring under an Imperfect, Drifting Instrument"], 12)
    _lines(c, 72, H - 220, ["GCACE — Grounded, Calibrated, Audited Control for LLM Evaluation"], 13, "Helvetica-Bold")
    _lines(c, 72, H - 245, ["A. Author, B. Author", "Department of Statistics, Northwind University"], 9)
    _lines(c, 72, H - 290, ["Figure 1: A control chart run on a drifting gauge raises false alarms."], 8, "Helvetica-Oblique")
    y = _lines(c, 72, H - 320, ["Abstract"], 12, "Helvetica-Bold")
    _lines(c, 72, y, [
        "Production LLM systems are monitored by another LLM acting as a judge, yet the judge itself is an",
        "uncalibrated and drifting measuring instrument. GCACE treats the judge as an instrument: it quantifies the",
        "judge's measurement error with a Bland-Altman analysis, corrects it with a small human-audit stream using",
        "doubly robust estimation (DRE), and monitors true quality with confidence-sequence Page-Hinkley detectors. Alarms",
        "are attributed to the system, the judge or the input distribution (change-point estimation), and an",
        "AI-specific HAZOP ranks the failure modes that the monitoring should watch.",
    ])
    c.showPage()
    # page 2: two columns
    _running(c, 2)
    left = ["1 Introduction",
            "Figure 2 summarises the GCACE pipeline.",
            "Quality gates in CI/CD assume the",
            "metric is reliable [1]. In LLM systems",
            "faithfulness is itself measured by a",
            "model whose errors drift (Smith et al.,",
            "2021). We propose to treat the judge as",
            "a gauge with known error.",
            "",
            "2 Research questions",
            "RQ1: How large is the judge's gauge",
            "error on production traffic?",
            "RQ2: Can a small audit stream rectify",
            "it without delaying detection [2]?",
            "E_t = prod_{s<=t} (1 + l_s (X_s - m_0))"]
    right = ["3 Methodology",
             "We run a Bland-Altman analysis on the judge,",
             "estimate true defect rates with",
             "doubly robust estimation, and",
             "monitor them with confidence-sequence",
             "Page-Hinkley detectors [3]. Change-point estimation",
             "separates system, judge and input",
             "changes. An AI-specific HAZOP ranks",
             "the failure modes to monitor.",
             "",
             "Table 1: Error sources and controls.",
             "4 Related work",
             "Conformal monitoring [4] and LLM",
             "evaluation suites (Lee et al., 2023)",
             "assume a fixed, reliable judge."]
    _lines(c, 72, H - 90, left, 9.5)
    _lines(c, W / 2 + 12, H - 90, right, 9.5)
    c.showPage()
    # page 3: references
    _running(c, 3)
    _lines(c, 72, H - 90, ["References", "[1] A. Smith. Quality gates for ML. 2021.", "[2] B. Lee. Judges that drift. 2023.",
                           "[3] C. Wu. Confidence-sequence inference. 2022.", "[4] D. Roe. Conformal monitoring. 2020."], 9)
    c.showPage()
    c.save()
    return buf.getvalue()


def _doc(pages: list[list[tuple[str, float, str]]], header: str | None = None) -> bytes:
    """pages: lists of (text, size, font) lines, set top-down."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for i, lines in enumerate(pages, 1):
        if header:
            _running(c, i, header, header)
        y = H - 90
        for text, size, font in lines:
            c.setFont(font, size)
            c.drawString(72, y, text)
            y -= size * 1.45
        c.showPage()
    c.save()
    return buf.getvalue()


B, R = "Helvetica-Bold", "Helvetica"


def soil_proposal_pdf() -> bytes:
    """A different research proposal, one column, plain headings, author-year citations."""
    return _doc([[
        ("Imperial College Business School", 8, R),
        ("Microbial Indicators of Soil Recovery after Wildfire", 20, B),
        ("J. Doe and K. Roe", 10, R),
        ("Summary", 12, B),
        ("We test whether soil microbial diversity predicts vegetation recovery two years after wildfire,", 10, R),
        ("using paired burned and unburned plots and 16S amplicon sequencing.", 10, R),
        ("Aims and objectives", 12, B),
        ("Aim 1: measure microbial diversity across a burn-severity gradient (Garcia et al., 2019).", 10, R),
        ("Aim 2: model recovery with mixed-effects regression (Bates et al., 2015; Zuur et al., 2009).", 10, R),
        ("Hypotheses", 12, B),
        ("H1: plots with higher fungal diversity recover faster (Smith et al., 2020).", 10, R),
        ("Methodology", 12, B),
        ("Soil cores from 40 paired plots, sequenced and analysed with mixed-effects regression.", 10, R),
        ("References", 12, B),
        ("Bates, D. et al. (2015). Mixed models. Journal of Statistical Software.", 9, R),
    ]], header="Draft for review")


def business_plan_pdf() -> bytes:
    return _doc([[
        ("CONFIDENTIAL", 8, R),
        ("FreshCrate", 26, B),
        ("Business plan 2027", 12, R),
        ("Executive summary", 12, B),
        ("FreshCrate delivers surplus produce boxes from local farms to city households every week.", 10, R),
        ("Business model", 12, B),
        ("Subscription at 25 GBP per month; revenue from boxes and a delivery fee. Market size: 2M households.", 10, R),
        ("Go-to-market", 12, B),
        ("Launch in two boroughs, customer acquisition through farm partners; pricing tested in the MVP.", 10, R),
        ("Related work", 12, B),
        ("Competitors include Oddbox and Too Good To Go (Smith et al., 2022) [1] [2] [3].", 10, R),
        ("References", 12, B),
        ("[1] Market report on food boxes, 2025.", 9, R),
    ]])


def hardware_spec_pdf() -> bytes:
    return _doc([[
        ("Rev B", 8, R),
        ("TrailBeacon Hardware Specification", 22, B),
        ("Overview", 12, B),
        ("A solar-powered beacon that reports trail conditions over LoRa from remote paths.", 10, R),
        ("Electronics", 12, B),
        ("ESP32 microcontroller, LoRa radio, temperature and soil-moisture sensors on a custom PCB.", 10, R),
        ("Enclosure", 12, B),
        ("IP67 enclosure, 18650 battery with 6-month battery life; schematic and bill of materials attached.", 10, R),
        ("Firmware", 12, B),
        ("Firmware wakes every 15 minutes, reads the sensors and sends a 20-byte packet.", 10, R),
    ]])


def product_spec_pdf() -> bytes:
    """A software product spec that has a related-work section and references: still a product."""
    return _doc([[
        ("ShiftSwap Product Specification", 22, B),
        ("Overview", 12, B),
        ("ShiftSwap is an app that lets hospital staff swap shifts with manager approval in two taps.", 10, R),
        ("Requirements", 12, B),
        ("Users can post a shift, offer a swap, and see approvals on a dashboard; onboarding in under 5 minutes.", 10, R),
        ("Pricing", 12, B),
        ("Per user per month subscription; the MVP launches with two hospitals.", 10, R),
        ("Related work", 12, B),
        ("Rota tools such as Allocate and Rotageek [1] focus on scheduling, not swaps (Brown et al., 2021) [2].", 10, R),
        ("References", 12, B),
        ("[1] Rota software review, 2024.", 9, R),
    ]])
