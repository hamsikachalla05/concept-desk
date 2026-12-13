"""Slide decks (PowerPoint or Keynote exported as PDF): one slide per page, read as slides.

A deck is not a document: each page has a slide title and a few bullets, the meaning is spread across slides, and
much of the page is branding, agenda, diagrams and charts. Reading it like a document puts agenda items into the
solution, diagram labels into the description and table rows into "equations". This module:

- recognises a deck from its pages (short pages, most opening with a short title line);
- gives each slide a role from its title: problem, solution, audience, technology, summary, agenda, closing, or
  other content (results, market, business model, traction, ...);
- recognises diagrams, charts and tables from their labels and numbers, and writes them as what they are
  ("Diagram on slide 5 (Proposed System Architecture): Moisture sensor; Inductive sensor; ...");
- leaves out the title slide's team and course lines, agenda, "thank you" and "questions" slides, and the
  branding repeated on every slide, and says so;
- keeps every other slide, labelled with its number and title, in the notes, so context across slides is kept.

The title is still chosen by `draft.choose_title` (largest text on slide 1, never branding or a caption).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

AGENDA_RE = re.compile(r"^(agenda|outline|contents|table of contents|today'?s? (agenda|plan|topics)|roadmap of (the )?talk|overview of (the )?"
                       r"(talk|presentation))$", re.I)
CLOSING_RE = re.compile(r"^(thank(s| you)\b.*|questions\??|any questions\??|q\s*&\s*a|contact( us)?|the end|let'?s talk)$", re.I)
ROLE_RES: list[tuple[str, re.Pattern]] = [
    ("summary", re.compile(r"^(abstract|summary|executive summary|overview|introduction|about( the)?( project| idea)?|the idea|"
                           r"(project )?description|in one (line|sentence)|elevator pitch|vision)$", re.I)),
    ("problem", re.compile(r"^(the\s+)?(problem( statement)?|challenges?|pain points?|motivation|background|the need|need|why( now| this)?|"
                           r"research gap|the gap|current (situation|scenario|system)|existing (system|solutions?)( and limitations)?|"
                           r"limitations of existing (systems?|solutions?))\b", re.I)),
    ("audience", re.compile(r"^(target\s+)?(audience|users?|customers?|customer segments?|beneficiaries|who (it'?s|it is|we serve) for|"
                            r"personas?|stakeholders)\b", re.I)),
    ("solution", re.compile(r"^(the\s+|our\s+|proposed\s+)?(solution|approach|methodology|methods?|system( design| architecture| overview)?|"
                            r"architecture|how it works|product|features?|proposal|framework|design|prototype|implementation|workflow|"
                            r"pipeline|modules?|(project\s+|research\s+)?aims?( and objectives)?|(project\s+|research\s+)?objectives?|"
                            r"research questions?|hypothes[ie]s|(key\s+|main\s+)?contributions?|block diagram|flow ?chart|data ?flow|"
                            r"decision flow|use cases?)\b", re.I)),
    ("tech", re.compile(r"^(tech(nology|nical)?( stack| requirements| used)?|stack|technologies( used)?|tools( used)?|"
                        r"(hardware|software)( and (hardware|software))? (requirements|components|used))\b", re.I)),
]
NUMBER_RE = re.compile(r"^[\s$€£₹(]*[-+]?\d[\d,.]*\s*(%|[kKmMbB]n?|d|days?|hrs?|h|x|ms|s|kg|g|cm|mm|km|mah|v|w)?\)?$", re.I)


@dataclass
class Slide:
    page: int
    title: str
    lines: list[str]
    role: str = "content"
    kind: str = "text"  # text | diagram | chart | table
    caption: str = ""
    extras: list[str] = field(default_factory=list)  # OCR text of pictures on the slide


def _clean(line: str) -> tuple[int, str]:
    """(indent level, text) for a bullet line."""
    s = line.strip()
    level = 1 if re.match(r"^[–\-◦○▪]\s", s) else 0
    return level, re.sub(r"^[•●▪◦○■□➢➤►\-–—*]+\s*", "", s).strip()


SOURCE_RE = re.compile(r"^(sources?|notes?|data|n\s*=)\b", re.I)


def _wordy(line: str) -> bool:
    if SOURCE_RE.match(line):
        return False
    return len(re.findall(r"[A-Za-z]{3,}", line)) >= 5 or bool(re.search(r"[.;:]\s|[.!?]$", line))


def is_deck(pages: list[dict]) -> bool:
    """Short pages that mostly open with a short title line, or landscape pages with little text."""
    texts = [p for p in pages if (p.get("text") or "").strip()]
    if len(pages) < 3 or len(texts) < 2:
        return False
    chars = sorted(len(p["text"]) for p in texts)
    median = chars[len(chars) // 2]
    if median > 900:
        return False
    if any("landscape" in p for p in pages):  # page shapes known: slides are landscape
        if sum(bool(p.get("landscape")) for p in pages) < 0.6 * len(pages):
            return False
    lines = [ln.strip() for p in texts for ln in p["text"].split("\n") if ln.strip()]
    if sum(len(ln.split()) >= 14 for ln in lines) > 0.25 * len(lines) or sum(ln.endswith(".") for ln in lines) >= 0.5 * len(lines):
        return False  # running sentences: a document, however short
    titled = 0
    for p in texts:
        first = next((ln.strip() for ln in p["text"].split("\n") if ln.strip()), "")
        if 2 <= len(first) <= 80 and not first.endswith((".", ",")) and not first.startswith(("•", "-", "–")):
            titled += 1
    return median <= 600 and titled >= 0.7 * len(texts)


def _row(line: str) -> bool:
    """A table row: a short label and at least one number ("Wet 150 94%"), not a sentence."""
    toks = line.split()
    words = [t for t in toks if re.fullmatch(r"[A-Za-z][A-Za-z'-]{2,}", t)]
    return 2 <= len(toks) <= 8 and 1 <= len(words) <= 3 and any(NUMBER_RE.match(t) for t in toks) and not _wordy(line)


def _kind(s: Slide, drawn: str) -> str:
    """diagram, chart or table from the slide's own lines and the text inside its drawings, else text."""
    body = [ln.strip() for ln in s.lines if ln.strip() and not SOURCE_RE.match(ln.strip())]
    if not body:
        return "text"
    tokens = [t for ln in body for t in ln.split()]
    numeric = sum(bool(NUMBER_RE.match(t)) for t in tokens)
    rows = [ln for ln in body if _row(ln)]
    if len(rows) >= 2 and len(rows) >= 0.5 * len(body) and not _row(body[0]) and not re.search(r"[.!?]$|[.;:]\s", body[0]):
        return "table"
    if numeric >= 2 and numeric >= 0.25 * len(tokens) and not any(_wordy(ln) for ln in body):
        return "chart"
    text = " ".join(" ".join(body).split())
    inside = " ".join(drawn.split())
    if inside and len(inside) >= 0.6 * len(text) and not any(re.search(r"[.;:]\s|[.!?]$", ln) and len(ln.split()) > 8 for ln in body):
        return "diagram"  # most of the slide's words are labels inside a drawing
    return "text"


def read_slides(pages: list[dict], visuals: list[dict], noise: set[str], norm, caption_re, page_no_re) -> list[Slide]:
    slides: list[Slide] = []
    for p in pages:
        lines = [ln.strip() for ln in (p.get("text") or "").split("\n")]
        lines = [ln for ln in lines if ln and norm(ln) not in noise and not page_no_re.match(ln)]
        title, rest = (lines[0], lines[1:]) if lines else ("", [])
        if title and (len(title) > 100 or title.startswith(("•", "●"))):
            title, rest = "", lines
        s = Slide(p["page"], title.rstrip(":"), [])
        for ln in rest:
            if caption_re.match(ln) and not s.caption:
                s.caption = ln
                continue
            level, text = _clean(ln)
            if text:
                s.lines.append(("  " * level) + text)
        here = [v for v in visuals if v["page"] == p["page"]]
        drawn = " ".join(v.get("ocr_text") or "" for v in here if v.get("kind") == "drawing" and v.get("status") == "read_from_text_layer")
        page_words = " ".join((p.get("text") or "").split())
        for v in here:  # text read by OCR from a picture, when it is not already the page's text
            t = " ".join((v.get("ocr_text") or "").split())
            if t and v.get("kind") != "page_scan" and v.get("status") != "read_from_text_layer" and t not in page_words:
                s.extras.append(t)
        t = s.title
        if p["page"] == pages[0]["page"]:
            s.role = "title"
        elif AGENDA_RE.match(t):
            s.role = "agenda"
        elif CLOSING_RE.match(t) or (not s.lines and CLOSING_RE.match(t or "")):
            s.role = "closing"
        else:
            for role, rx in ROLE_RES:
                if rx.match(t):
                    s.role = role
                    break
        s.kind = _kind(s, drawn)
        slides.append(s)
    return slides


def render(s: Slide) -> str:
    """The slide's content as text a reader (and the research) can use."""
    where = f"slide {s.page}" + (f" ({s.title})" if s.title else "")
    items = [ln.strip() for ln in s.lines] + s.extras
    if s.kind == "diagram":
        out = f"Diagram on {where}, its labels: " + "; ".join(items)
    elif s.kind == "chart":
        out = f"Chart on {where}, its labels and values: " + " ".join(items)
    elif s.kind == "table":
        out = f"Table on {where}: " + " / ".join(items)
    else:
        out = "; ".join(items)
    if s.caption:
        out += f" ({s.caption})"
    return out.strip()


def sentences(s: Slide, limit: int = 3) -> str:
    """The first bullets of a text slide as sentences."""
    picks = [ln.strip() for ln in s.lines if not ln.startswith("  ")][:limit]
    return " ".join(p if p.endswith((".", "!", "?")) else p + "." for p in picks)
