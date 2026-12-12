"""Local OCR with Tesseract (English only for the beta). Runs inside the extraction worker.

Nothing here leaves the machine. pytesseract writes the picture and Tesseract's answer to
temporary files; the worker points the temporary folder at a private folder that is
deleted when the job ends, even if the job is killed.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass

WINDOWS_DEFAULTS = (r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe")
LANG = "eng"


@dataclass
class OcrResult:
    text: str
    words: int
    confidence: float  # mean word confidence, 0-100; 0 when nothing was read
    error: str | None = None  # why OCR could not run (not installed, timed out, failed)


def find_tesseract(configured: str | None = None) -> str | None:
    """The tesseract program, or None. Checks the setting, then PATH, then the usual Windows folders."""
    for candidate in (configured, shutil.which("tesseract"), *([p for p in WINDOWS_DEFAULTS] if os.name == "nt" else [])):
        if candidate and os.path.isfile(candidate):
            return candidate
    return None


def tesseract_version(cmd: str | None) -> str | None:
    if not cmd:
        return None
    try:
        import pytesseract

        pytesseract.pytesseract.tesseract_cmd = cmd
        return str(pytesseract.get_tesseract_version())
    except Exception:
        return None


def read_image(img, cmd: str | None, timeout: float) -> OcrResult:
    """OCR one picture (a PIL image). Never raises: a failure comes back as `error`."""
    if not cmd:
        return OcrResult("", 0, 0.0, "OCR is not installed on this server")
    try:
        import pytesseract
        from pytesseract import Output

        pytesseract.pytesseract.tesseract_cmd = cmd
        data = pytesseract.image_to_data(img.convert("L"), lang=LANG, config="--psm 3", timeout=timeout, output_type=Output.DICT)
    except RuntimeError as exc:  # pytesseract raises RuntimeError("Tesseract process timeout")
        return OcrResult("", 0, 0.0, "OCR timed out" if "timeout" in str(exc).lower() else "OCR failed")
    except Exception:
        return OcrResult("", 0, 0.0, "OCR failed")
    lines: dict[tuple[int, int, int], list[str]] = {}
    confs: list[float] = []
    for i, word in enumerate(data.get("text", [])):
        word = (word or "").strip()
        try:
            conf = float(data["conf"][i])
        except (TypeError, ValueError):
            conf = -1.0
        if not word or conf < 0:
            continue
        confs.append(conf)
        lines.setdefault((data["block_num"][i], data["par_num"][i], data["line_num"][i]), []).append(word)
    text = "\n".join(" ".join(ws) for _, ws in sorted(lines.items()))
    return OcrResult(text, len(confs), round(sum(confs) / len(confs), 1) if confs else 0.0)
