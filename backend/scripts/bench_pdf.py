"""Time and peak memory of PDF extraction, for checking a host's memory limit (Render free: 512 MB).

    python -m scripts.bench_pdf            # uses Tesseract if installed
    python -m scripts.bench_pdf --write DIR  # saves the test PDFs, to upload them to a running server

Builds worst-case 30-page PDFs in memory (text, scanned, mixed, and a 7.5 MB file of
large photos), runs each through the real worker process, and prints the time taken, the
worker's peak memory and this process's peak memory (which, like the server, holds the file
and the result). Nothing is written to disk except the worker's own temporary folder.
"""

from __future__ import annotations

import io
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))

import pdf_factory as pf  # noqa: E402
from PIL import Image  # noqa: E402

from app.routers.uploads import _cfg  # noqa: E402
from app.uploads.extract import peak_memory_mb  # noqa: E402
from app.uploads.worker import run_blocking  # noqa: E402

LINES = ["Lecture to Flashcards: a study app for university students.",
         "Students forget most of a lecture within a week, and rewriting notes takes hours."] * 12


def noisy_photo(w: int, h: int, seed: int) -> Image.Image:
    """A photo-like picture that does not compress well, so the file gets big."""
    import random

    rnd = random.Random(seed)
    im = Image.effect_noise((w, h), 80).convert("RGB")
    for _ in range(20):
        x, y = rnd.randrange(w), rnd.randrange(h)
        im.paste((rnd.randrange(255), rnd.randrange(255), rnd.randrange(255)), (x, y, min(w, x + 200), min(h, y + 200)))
    return im


def jpeg_pdf(pages: int, side: int) -> bytes:
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(pf.W, pf.H))
    for i in range(pages):
        b = io.BytesIO()
        noisy_photo(side, int(side * 0.7), i).save(b, "JPEG", quality=75)
        b.seek(0)
        c.drawString(72, pf.H - 72, f"Page {i + 1}: prototype photo")
        c.drawImage(ImageReader(b), 72, 200, 450, 315)
        c.showPage()
    c.save()
    return buf.getvalue()


def cases() -> dict[str, bytes]:
    scan = pf.text_picture(LINES[:14], size=(1700, 2200), font=40)
    mixed_page = {"text": LINES, "logo": True, "chart": True,
                  "picture": pf.text_picture(["Revision plan", "Day 1 review all cards"]), "picture_box": (72, 330, 300, 120)}
    return {
        "30 text pages": pf.build([{"text": LINES} for _ in range(30)]),
        "30 scanned pages (OCR on every page)": pf.build([{"scan": scan} for _ in range(30)]),
        "30 mixed pages (text, screenshot, chart, logo)": pf.build([mixed_page for _ in range(30)]),
        "30 pages of large photos (7.5 MB)": jpeg_pdf(30, 1020),
    }


def main() -> None:
    if len(sys.argv) > 2 and sys.argv[1] == "--write":  # save the cases, to send them to a running server
        for i, (name, data) in enumerate(cases().items()):
            Path(sys.argv[2], f"case{i}.pdf").write_bytes(data)
            print(f"case{i}.pdf  {len(data) / 1048576:.1f} MB  {name}")
        return
    cfg = _cfg()
    print(f"OCR: {'Tesseract at ' + cfg['ocr_cmd'] if cfg['ocr_cmd'] else 'not installed (OCR steps skipped)'}")
    print(f"{'case':48} {'size':>8} {'pages':>5} {'seconds':>8} {'worker peak':>12} {'visuals':>8}")
    for name, data in cases().items():
        t0 = time.monotonic()
        out = run_blocking(data, cfg, 600)
        secs = time.monotonic() - t0
        vis = sum(len(p["visuals"]) for p in out.pages)
        peak = out.stats.get("peak_memory_mb")
        print(f"{name:48} {len(data) / 1048576:7.1f}M {len(out.pages):5} {secs:8.1f} {str(peak) + ' MB':>12} {vis:8}"
              + (f"  error={out.error}" if out.error else "") + ("  TIMED OUT" if out.timed_out else ""))
    print(f"this process (holds each file and result, like the server): peak {peak_memory_mb()} MB")


if __name__ == "__main__":
    main()
