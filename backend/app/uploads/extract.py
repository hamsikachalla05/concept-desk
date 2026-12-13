"""Reads a PDF page by page: its text, its pictures and drawings, and OCR where it is needed.

Runs inside the extraction worker process (worker.py), never in the web server's own process,
so a hostile or huge file can be stopped by killing the process. Nothing here makes a network
request or writes anything but Tesseract's temporary files (in the worker's private folder).

Every page is looked at on its own; OCR is not only a fallback for documents with no text:
- a text page is read from its text layer;
- a scanned page (little or unreadable text, one picture covering most of the page) is OCR'd whole;
- on any page, each significant picture is OCR'd on its own, so a screenshot inside a text PDF
  is read too; drawings made of many lines (charts, flowcharts, diagrams) are found from the
  page's vector paths.
Pictures that look decorative (tiny, repeated on many pages, a background behind text) are
skipped, but listed with the reason: the rules are a guess, and the person can review them.
Every visual ends with a status and a reason. Nothing is dropped without being listed.

Reuses the approach of resume-analyzer-backend (MIT): text layer first, Tesseract OCR via
pytesseract next, and a plain "could not be read" message last. That code reads the whole
document with PyMuPDF and runs OCR only when the whole document has no text; this one works
per page and per visual, and uses pypdfium2 (BSD/Apache) instead of PyMuPDF (AGPL).
"""

from __future__ import annotations

import hashlib
import io
import re
import sys
import time
from collections.abc import Iterator
from typing import Any

from .ocr import OcrResult, read_image

CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f​-‏‪-‮⁦-⁩﻿]")
GOOD_CHAR_RE = re.compile(r"[\w\s.,;:!?'\"()\[\]{}/\\@#%&*+=<>|~^$€£₹-]")

MIN_PAGE_TEXT = 40  # characters; less than this and a page counts as having no text layer
SMALL_IMAGE_PX = 48  # pictures narrower or shorter than this are icons or bullets
SMALL_IMAGE_PCT = 2  # percent of the page
REPEAT_PAGES = 3  # the same picture on this many pages is a logo or header
BACKGROUND_PCT = 85
SCAN_PCT = 50
AI_MIN_PCT = 10  # a visual must cover this much of the page to be offered to an image-capable model
AI_MAX_WORDS = 8  # ... and OCR must have found fewer words than this (or been unsure)
AI_MAX_CONF = 60
DRAWING_MIN_PATHS = 8
DRAWING_MIN_PCT = 5
CHART_MIN_PATHS = 20
TABLE_TEXT_CHARS = 300  # a drawing with this much text inside is a table or text box: its text layer is enough
MAX_OBJECTS = 20_000  # per page; a page with more is treated as one big drawing
PREVIEW_SIDE_AI = 1024
PREVIEW_SIDE = 512


class ExtractError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def clean_text(text: str) -> str:
    text = CONTROL_RE.sub("", text.replace("\r\n", "\n").replace("\r", "\n"))
    text = re.sub(r"[ \t]+\n", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def garbled(text: str) -> bool:
    """A text layer that is mostly symbols or replacement characters (a broken font map)."""
    chars = [c for c in text if not c.isspace()]
    if not chars:
        return False
    good = sum(1 for c in chars if GOOD_CHAR_RE.match(c))
    return good / len(chars) < 0.6 or text.count("�") > 0.05 * len(chars)


def peak_memory_mb() -> float | None:
    """This process's peak memory, for the benchmark and the logs."""
    try:
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes

            class PMC(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                            ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                            ("PeakPagefileUsage", ctypes.c_size_t)]

            pmc = PMC()
            pmc.cb = ctypes.sizeof(PMC)
            k32 = ctypes.WinDLL("kernel32")
            psapi = ctypes.WinDLL("psapi")
            k32.GetCurrentProcess.restype = wintypes.HANDLE
            psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
            if psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
                return round(pmc.PeakWorkingSetSize / 1048576, 1)
            return None
        import resource

        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)  # KB on Linux
    except Exception:
        return None


# ------------------------------------------------------------------ geometry


def _clip(b: tuple[float, float, float, float], w: float, h: float) -> tuple[float, float, float, float]:
    x0, y0, x1, y1 = b
    return max(0.0, min(x0, x1)), max(0.0, min(y0, y1)), min(w, max(x0, x1)), min(h, max(y0, y1))


def _area(b) -> float:
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def _near(a, b, gap: float = 12.0) -> bool:
    return not (a[2] + gap < b[0] or b[2] + gap < a[0] or a[3] + gap < b[1] or b[3] + gap < a[1])


def _union(a, b):
    return min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])


def cluster(boxes: list[tuple[float, float, float, float]]) -> list[tuple[tuple[float, float, float, float], int]]:
    """Group drawing paths that touch or nearly touch: (box, number of paths) per group."""
    groups: list[list] = []
    for b in sorted(boxes, key=lambda b: (-b[3], b[0])):
        for g in groups:
            if _near(g[0], b):
                g[0] = _union(g[0], b)
                g[1] += 1
                break
        else:
            groups.append([b, 1])
    merged = True
    while merged:  # groups that grew into each other
        merged = False
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                if _near(groups[i][0], groups[j][0]):
                    groups[i] = [_union(groups[i][0], groups[j][0]), groups[i][1] + groups[j][1]]
                    del groups[j]
                    merged = True
                    break
            if merged:
                break
    return [(tuple(g[0]), g[1]) for g in groups]


# ------------------------------------------------------------------ reading


def open_document(data: bytes):
    import pypdfium2 as pdfium

    try:
        return pdfium.PdfDocument(data)
    except pdfium.PdfiumError as exc:
        if getattr(exc, "err_code", None) == 4 or "password" in str(exc).lower():
            raise ExtractError("encrypted", "This PDF is password-protected. Remove the password and upload it again.") from None
        raise ExtractError("damaged", "This file looks damaged and can't be read as a PDF.") from None
    except Exception:
        raise ExtractError("damaged", "This file looks damaged and can't be read as a PDF.") from None


def _survey(page, w: float, h: float) -> dict[str, Any]:
    """Pictures and drawing paths on one page, without decoding or rendering anything."""
    import pypdfium2.raw as raw

    images, paths, too_many = [], [], False
    for n, obj in enumerate(page.get_objects(filter=(raw.FPDF_PAGEOBJ_IMAGE, raw.FPDF_PAGEOBJ_PATH), max_depth=4)):
        if n >= MAX_OBJECTS:
            too_many = True
            break
        try:
            box = _clip(obj.get_bounds(), w, h)
        except Exception:
            continue
        if obj.type == raw.FPDF_PAGEOBJ_IMAGE:
            try:
                px = tuple(obj.get_px_size())
            except Exception:
                px = (0, 0)
            try:
                digest = hashlib.sha1(obj.get_data(decode_simple=False)).hexdigest()
            except Exception:
                digest = f"{px}-{box}"
            images.append({"box": box, "px": px, "hash": digest})
        else:
            if _area(box) >= 0.9 * w * h:  # a page border or background fill
                continue
            if box[2] - box[0] < 0.5 and box[3] - box[1] < 0.5:
                continue
            paths.append(box)
    return {"images": images, "paths": paths, "too_many": too_many}


def _ordered_text(tp, w: float, h: float) -> tuple[str, int]:
    """The page's text in reading order. pdfium returns text in the order it was drawn; for a
    page set in two columns that can interleave lines, so the columns are read one after the
    other, below any full-width part at the top (title, abstract). Returns (text, columns)."""
    full = tp.get_text_bounded()
    try:
        n = tp.count_rects()
        rects = [tp.get_rect(i) for i in range(min(n, 4000))]
    except Exception:
        return full, 1
    mid = w / 2
    left = [r for r in rects if r[2] < mid - 2]
    right = [r for r in rects if r[0] > mid + 2]
    span = [r for r in rects if r[0] < mid - 2 and r[2] > mid + 2]
    if len(left) < 8 or len(right) < 8 or len(span) > (len(left) + len(right)) / 2:
        return full, 1
    col_top = max(max(r[3] for r in left), max(r[3] for r in right))
    above = [r for r in span if r[1] >= col_top - 2]  # full-width lines over the columns
    cut = min((r[1] for r in above), default=h)
    cut = min(cut, col_top + 2) if above else col_top + 2
    parts = [tp.get_text_bounded(0, cut, w, h) if above else "",
             tp.get_text_bounded(0, 0, mid, cut), tp.get_text_bounded(mid, 0, w, cut)]
    return "\n\n".join(p.strip() for p in parts if p.strip()), 2


def _sized_lines(tp, limit: int = 80) -> list[dict[str, Any]]:
    """The first page's lines with their font size and height on the page, to find the title. A new
    line starts at a line break or where the baseline moves by more than half the type size."""
    import ctypes

    import pypdfium2.raw as raw

    out: list[dict[str, Any]] = []
    cur: list[str] = []
    size, top, base = 0.0, 0.0, None
    x, y = ctypes.c_double(), ctypes.c_double()
    try:
        n = min(tp.count_chars(), 6000)
    except Exception:
        return out

    def flush() -> None:
        text = " ".join(clean_text("".join(cur)).split())
        if text:
            out.append({"text": text, "size": round(size, 1), "top": round(top, 1)})

    for i in range(n):
        ch = chr(raw.FPDFText_GetUnicode(tp.raw, i) or 32)
        if ch in "\r\n":
            flush()
            cur, size, base = [], 0.0, None
            if len(out) >= limit:
                break
            continue
        fs = float(raw.FPDFText_GetFontSize(tp.raw, i))
        if raw.FPDFText_GetCharOrigin(tp.raw, i, ctypes.byref(x), ctypes.byref(y)) and not ch.isspace():
            if base is not None and cur and abs(y.value - base) > 0.6 * max(min(fs, size or fs), 1.0):
                flush()
                cur, size = [], 0.0
            if not cur or not "".join(cur).strip():
                top = y.value
            base = y.value
        cur.append(ch)
        if not ch.isspace():
            size = max(size, fs)
    if cur:
        flush()
    return out[:limit]


def _render(page, box, w: float, h: float, max_side: int, max_scale: float):
    """A picture of one area of a page (PDF points), at most max_side pixels on its longer side."""
    bw, bh = max(1.0, box[2] - box[0]), max(1.0, box[3] - box[1])
    scale = min(max_scale, max_side / max(bw, bh))
    crop = (box[0], box[1], max(0.0, w - box[2]), max(0.0, h - box[3]))
    return page.render(scale=scale, crop=crop).to_pil()


def _jpeg(img, side: int) -> bytes:
    img = img.convert("RGB")
    if max(img.size) > side:
        img.thumbnail((side, side))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=70, optimize=True)
    return buf.getvalue()


class Budget:
    def __init__(self, cfg: dict[str, Any]):
        self.ocr_left = int(cfg["max_ocr_regions"])
        self.previews_left = int(cfg["max_previews"])


def run(data: bytes, cfg: dict[str, Any]) -> Iterator[tuple[str, Any]]:
    """Yields ("meta", {...}), then ("page", {...}) for each page in order, then ("stats", {...})."""
    t0 = time.monotonic()
    doc = open_document(data)
    try:
        count = len(doc)
        if count == 0:
            raise ExtractError("empty", "This PDF has no pages.")
        if count > cfg["max_pages"]:
            raise ExtractError("too_many_pages", f"This PDF has {count} pages. The limit is {cfg['max_pages']} pages.")
        yield "meta", {"page_count": count}

        # First pass: what is on every page, so pictures repeated across pages are recognised.
        surveys = []
        for i in range(count):
            page = doc[i]
            try:
                w, h = page.get_size()
                surveys.append({"w": w, "h": h, **_survey(page, w, h)})
            finally:
                page.close()
        seen: dict[str, set[int]] = {}
        for i, s in enumerate(surveys):
            for im in s["images"]:
                seen.setdefault(im["hash"], set()).add(i)

        budget = Budget(cfg)
        for i in range(count):
            if cfg.get("debug_sleep"):
                time.sleep(cfg["debug_sleep"])
            page = doc[i]
            try:
                yield "page", _page(page, i + 1, surveys[i], seen, budget, cfg)
            finally:
                page.close()
        yield "stats", {"seconds": round(time.monotonic() - t0, 2), "peak_memory_mb": peak_memory_mb()}
    finally:
        doc.close()


def _visual(page_no: int, k: int, kind: str, box, w: float, h: float, **extra) -> dict[str, Any]:
    return {"id": f"p{page_no}-v{k}", "page": page_no, "kind": kind, "box": [round(x, 1) for x in box],
            "area_pct": int(round(100 * _area(box) / (w * h))) if w * h else 0, "status": "", "reason": "",
            "ocr_text": "", "ocr_words": 0, "ocr_confidence": 0.0, "ai_candidate": False, "preview": None, **extra}


def _ocr_into(v: dict, result: OcrResult) -> None:
    v["ocr_text"], v["ocr_words"], v["ocr_confidence"] = clean_text(result.text), result.words, result.confidence


def _page(page, page_no: int, s: dict, seen: dict[str, set[int]], budget: Budget, cfg: dict) -> dict[str, Any]:
    w, h = s["w"], s["h"]
    tp = page.get_textpage()
    try:
        text, columns = _ordered_text(tp, w, h)
        text = clean_text(text)
        bad_text = garbled(text)
        has_text = len(text) >= MIN_PAGE_TEXT and not bad_text
        visuals: list[dict] = []
        notes: list[str] = []
        if bad_text:
            notes.append("The text layer on this page is unreadable (a broken font), so it was read by OCR instead.")
        ocr_cmd, ocr_timeout = cfg.get("ocr_cmd"), float(cfg["ocr_timeout"])
        max_side, max_px = int(cfg["render_max_side"]), int(cfg["max_image_pixels"])

        def ocr(v: dict, img) -> None:
            if budget.ocr_left <= 0:
                v["ocr_error"] = f"the limit of {cfg['max_ocr_regions']} OCR readings for one document was reached"
                return
            budget.ocr_left -= 1
            result = read_image(img, ocr_cmd, ocr_timeout)
            _ocr_into(v, result)
            if result.error:
                v["ocr_error"] = result.error

        def preview(v: dict, img=None, box=None) -> None:
            if budget.previews_left <= 0:
                v["preview_note"] = f"no preview: the limit of {cfg['max_previews']} previews for one document was reached"
                return
            side = PREVIEW_SIDE_AI if v["ai_candidate"] else PREVIEW_SIDE
            try:
                if img is None:
                    img = _render(page, box, w, h, side, 3.0)
                v["preview"] = _jpeg(img, side)
                budget.previews_left -= 1
            except Exception:
                v["preview_note"] = "no preview: this area could not be drawn"

        # Scanned page: no usable text layer and one picture covering most of the page.
        big = [im for im in s["images"] if 100 * _area(im["box"]) / (w * h) >= SCAN_PCT]
        scanned = not has_text and bool(big)
        k = 0
        if scanned:
            k += 1
            v = _visual(page_no, k, "page_scan", (0.0, 0.0, w, h), w, h)
            if any(im["px"][0] * im["px"][1] > max_px for im in big):
                v["status"], v["reason"] = "not_interpreted", "the scanned image is too large to process safely"
            else:
                img = _render(page, (0.0, 0.0, w, h), w, h, max_side, 300 / 72)
                ocr(v, img)
                v["ai_candidate"] = "ocr_error" in v or v["ocr_words"] < AI_MAX_WORDS
                _settle(v)
                preview(v, img=img)
                del img
            visuals.append(v)

        for im in s["images"]:
            if scanned and im in big:
                continue
            k += 1
            v = _visual(page_no, k, "image", im["box"], w, h, px=list(im["px"]))
            pages_with = len(seen.get(im["hash"], ()))
            if pages_with >= REPEAT_PAGES and v["area_pct"] < 25:
                v["status"], v["reason"] = "decorative_skipped", f"the same picture appears on {pages_with} pages (a logo or header)"
            elif min(im["px"]) < SMALL_IMAGE_PX or v["area_pct"] < SMALL_IMAGE_PCT:
                v["status"], v["reason"] = "decorative_skipped", "small picture (an icon, bullet or similar)"
            elif v["area_pct"] >= BACKGROUND_PCT and has_text:
                v["status"], v["reason"] = "decorative_skipped", "a full-page picture behind the page's text (a background or a scan with its own text layer)"
            elif im["px"][0] * im["px"][1] > max_px:
                v["status"], v["reason"] = "not_interpreted", f"the picture is too large to process safely ({im['px'][0]}×{im['px'][1]} pixels)"
            if v["status"]:
                if v["status"] == "decorative_skipped" and v["area_pct"] >= 1:
                    preview(v, box=im["box"])
                visuals.append(v)
                continue
            img = _render(page, im["box"], w, h, max_side, 300 / 72)
            ocr(v, img)
            v["ai_candidate"] = v["area_pct"] >= AI_MIN_PCT and (
                "ocr_error" in v or v["ocr_words"] < AI_MAX_WORDS or v["ocr_confidence"] < AI_MAX_CONF)
            _settle(v)
            preview(v, img=img)
            del img
            visuals.append(v)

        minor = 0
        groups = cluster(s["paths"])
        if s["too_many"]:
            notes.append("This page has a very large number of drawing objects; only the first part was examined.")
        for box, n in groups:
            pct = 100 * _area(box) / (w * h)
            if n < DRAWING_MIN_PATHS or pct < DRAWING_MIN_PCT:
                minor += n
                continue
            k += 1
            v = _visual(page_no, k, "drawing", box, w, h, paths=n)
            inside = clean_text(tp.get_text_bounded(*box))
            v["text_inside"] = inside
            if len(inside) >= TABLE_TEXT_CHARS:
                v["status"], v["reason"] = "read_from_text_layer", "a table or text box: its text is in the page text"
            else:
                if len(inside) < 10:  # labels drawn as shapes, not text: OCR them
                    img = _render(page, box, w, h, max_side, 300 / 72)
                    ocr(v, img)
                    del img
                v["ai_candidate"] = n >= CHART_MIN_PATHS and v["area_pct"] >= AI_MIN_PCT
                if v["ai_candidate"]:
                    v["status"] = "needs_ai"
                    v["reason"] = "a chart, flowchart or diagram: its labels were read, but its meaning needs an image-capable model"
                elif inside or v["ocr_words"]:
                    v["status"], v["reason"] = "read_from_text_layer" if inside else "read_by_ocr", "a small drawing; its labels were read"
                else:
                    v["status"], v["reason"] = "not_interpreted", "a small drawing with no text; it was not sent to an AI model by default"
            preview(v, box=box)
            visuals.append(v)
        if minor:
            notes.append(f"{minor} lines, borders or underlines were ignored as layout.")

        if scanned:
            kind = "scanned"
        elif has_text:
            kind = "mixed" if any(v["status"] != "decorative_skipped" for v in visuals) else "text"
        elif any(v["status"] != "decorative_skipped" for v in visuals):
            kind = "visual"
        else:
            kind = "blank"
        if bad_text:
            text = ""
        if scanned:  # the OCR text is the page's text
            text, has_text = visuals[0]["ocr_text"], bool(visuals[0]["ocr_text"])
        return {"page": page_no, "kind": kind, "landscape": w > h * 1.1, "text": text if has_text else "", "chars": len(text) if has_text else 0,
                "visuals": visuals, "notes": notes, "columns": columns,
                "lines": _sized_lines(tp) if page_no == 1 else []}
    finally:
        tp.close()


def _settle(v: dict) -> None:
    """The status of a picture after OCR."""
    if v.get("ocr_error") and v["ai_candidate"]:
        v["status"] = "needs_ai"
        v["reason"] = f"not read by OCR ({v['ocr_error']}); an image-capable model can describe it"
    elif v.get("ocr_error"):
        v["status"], v["reason"] = "not_interpreted", f"not read: {v['ocr_error']}"
    elif v["ai_candidate"]:
        v["status"] = "needs_ai"
        v["reason"] = ("OCR found little or uncertain text; this looks like a chart, diagram, photo or screenshot "
                       "that needs an image-capable model to describe")
    elif v["ocr_words"] >= 3:
        v["status"], v["reason"] = "read_by_ocr", f"{v['ocr_words']} words read by OCR"
    else:
        v["status"] = "not_interpreted"
        v["reason"] = "no readable text, and too small to send to an AI model by default"
