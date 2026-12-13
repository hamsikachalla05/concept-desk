"""PDF upload: read a PDF on this server, then (only with the person's consent) ask a language
model to draft the idea form from it. See docs/PDF_UPLOADS.md.

Temporary processing versus what is kept:
- The PDF is held in this process's memory while it is read and dropped when the response is
  sent. The extraction worker keeps nothing; its temporary folder is deleted at the end.
- The extracted text, OCR text and pictures go back to the browser only. The server keeps a
  one-time ticket with fingerprints (SHA-256) of them for `pdf_ticket_minutes`, so the AI draft
  can only be asked for content that really came from an upload counted against the limits.
- Nothing from the PDF is written to the database, the logs or the model-answer cache. Only
  what the person submits with the idea form (including the optional PDF notes) is stored,
  like any other idea.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
import io
import logging
import re
import secrets
import time
import unicodedata
from dataclasses import dataclass, field
from urllib.parse import unquote

from fastapi import APIRouter, Depends, HTTPException, Request, status

from .. import limits, stats
from ..http import SecureClientError, log_safely
from ..config import get_settings
from ..db import session_scope
from ..llm.client import LLMError
from ..llm.providers import Image, LLMProvider, configured_providers
from ..llm.router import FallbackLLM
from ..session import desk_session
from ..uploads import draft as drafting
from ..uploads import worker
from ..uploads.ocr import find_tesseract
from ..uploads.schemas import (DraftIn, DraftResult, PageOut, ProviderPolicy, UploadInfo, UploadOut, VisualOut)

log = logging.getLogger("concept_desk.uploads")
router = APIRouter(prefix="/api/uploads", tags=["uploads"])

CONSENT_VERSION = "2026-12-12"
PDF_TYPES = {"application/pdf", "application/x-pdf"}
DRAFT_MAX_BYTES = 8 * 1024 * 1024
RETENTION = ("Your PDF is read on this server and deleted from memory as soon as it has been read; it is never saved. "
             "The extracted text and pictures are sent back to this browser only, and nothing from the PDF is stored unless "
             "you submit it in the idea form. What you submit is stored with your idea, like any idea, until you delete it "
             "or it is removed automatically.")
POLICIES = {
    "gemini": ("Google may use what is sent through the free tier of the Gemini API to improve its products, and human "
               "reviewers may read it. On the paid tier it is not used that way.", "https://ai.google.dev/gemini-api/terms"),
    "groq": ("Groq's own terms decide how it handles what is sent to its API.", "https://groq.com/privacy-policy/"),
    "openrouter": ("Concept Desk asks OpenRouter to use only hosts that do not store or train on what is sent; each host's "
                   "own terms still apply.", "https://openrouter.ai/privacy"),
}

_busy: set[str] = set()  # browsers with an upload being read


# ------------------------------------------------------------------ tickets


@dataclass
class Ticket:
    desk: str
    expires: float
    page_count: int
    pages: dict[int, str]  # page -> sha256 of its text
    visuals: dict[str, str]  # visual id -> sha256 of (page, kind, OCR text, preview)
    candidates: list[str] = field(default_factory=list)


_tickets: dict[str, Ticket] = {}
_tickets_lock = asyncio.Lock()
MAX_TICKETS = 1000


def _sha(*parts: object) -> str:
    h = hashlib.sha256()
    for p in parts:
        h.update(str(p if p is not None else "").encode("utf-8", "surrogatepass"))
        h.update(b"\x00")
    return h.hexdigest()


def _visual_digest(page: int, kind: str, ocr_text: str, preview: str | None) -> str:
    return _sha(page, kind, ocr_text, preview)


def _prune(now: float) -> None:
    for k in [k for k, t in _tickets.items() if t.expires < now]:
        del _tickets[k]
    while len(_tickets) >= MAX_TICKETS:
        del _tickets[next(iter(_tickets))]


# ------------------------------------------------------------------ helpers


def safe_filename(raw: str | None) -> str:
    """For display only: never used as a path."""
    name = unquote(raw or "")[:500]
    name = re.split(r"[\\/]", name)[-1]
    name = "".join(c for c in unicodedata.normalize("NFC", name) if unicodedata.category(c)[0] not in ("C",))
    return name.strip()[:120] or "document.pdf"


def looks_like_pdf(data: bytes) -> bool:
    """The PDF signature must open the file (a few stray bytes before it are allowed, as readers allow)."""
    i = data.find(b"%PDF-", 0, 1024)
    return i != -1 and not data[:i].strip(b"\x00\t\n\r\f ").translate(None, bytes(range(128, 256)))


def _info_providers() -> list[ProviderPolicy]:
    s = get_settings()
    if s.llm_provider.lower() == "none":
        return []
    out = []
    for p in configured_providers(s):
        text, url = POLICIES.get(p.name, ("See the provider's own terms.", ""))
        out.append(ProviderPolicy(provider=p.name, label=p.label.replace("Language model fallback", "Language model"),
                                  receives="text and images" if p.supports_images(p.model_for("pdf_draft")) else "text only",
                                  policy=text, url=url))
    return out


def _cfg() -> dict:
    s = get_settings()
    cfg = {"max_pages": s.pdf_max_pages, "ocr_cmd": find_tesseract(s.tesseract_cmd), "ocr_timeout": s.pdf_ocr_timeout_seconds,
           "max_ocr_regions": s.pdf_max_ocr_regions, "max_previews": s.pdf_max_previews, "max_image_pixels": s.pdf_max_image_pixels,
           "render_max_side": s.pdf_render_max_side}
    return cfg


async def _read_body(request: Request, cap: int, what: str) -> bytes:
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > cap:
        raise HTTPException(413, f"{what} is larger than {cap // (1024 * 1024)} MB.")
    buf = bytearray()
    async for chunk in request.stream():
        buf += chunk
        if len(buf) > cap:  # stop reading at once, whatever the header said
            raise HTTPException(413, f"{what} is larger than {cap // (1024 * 1024)} MB.")
    return bytes(buf)


def _refuse(code: int, message: str, refund: list[str] | None = None) -> None:
    if refund:
        limits.refund_upload(refund)
    raise HTTPException(code, message)


# ------------------------------------------------------------------ endpoints


@router.get("/info", response_model=UploadInfo)
def upload_info() -> UploadInfo:
    s = get_settings()
    providers = _info_providers()
    return UploadInfo(max_bytes=s.pdf_max_bytes, max_pages=s.pdf_max_pages, ocr_available=find_tesseract(s.tesseract_cmd) is not None,
                      ocr_languages=["English"], vision_available=any(p.receives == "text and images" for p in providers),
                      max_vision_images=s.pdf_max_vision_images, providers=providers, consent_version=CONSENT_VERSION,
                      retention=RETENTION)


@router.post("/pdf", response_model=UploadOut)
async def upload_pdf(request: Request, desk: str = Depends(desk_session)) -> UploadOut:
    s = get_settings()
    # Cheap checks first: nothing is counted or read for a request that is plainly wrong.
    ctype = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
    filename = safe_filename(request.headers.get("x-filename"))
    if ctype not in PDF_TYPES or not filename.lower().endswith(".pdf"):
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Only PDF files can be uploaded (not images, Word or text files).")
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > s.pdf_max_bytes:
        raise HTTPException(413, f"The file is larger than {s.pdf_max_bytes // (1024 * 1024)} MB.")
    if desk in _busy:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Your previous PDF is still being read. Wait for it to finish.")

    # Then the daily limits, counted atomically before the file is read or parsed.
    db = session_scope()
    try:
        taken = limits.take_upload(db, desk, request)
    finally:
        db.close()
    stats.count("pdf_uploads")

    _busy.add(desk)
    data = b""
    try:
        try:
            data = await _read_body(request, s.pdf_max_bytes, "The file")
        except HTTPException:
            limits.refund_upload(taken)
            raise
        if not data:
            _refuse(status.HTTP_400_BAD_REQUEST, "The file is empty.", taken)
        if not looks_like_pdf(data):
            _refuse(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "This file is not a PDF, whatever its name says. Only PDF files can be uploaded.", taken)

        t0 = time.monotonic()
        out = await worker.extract(data, _cfg(), s.pdf_timeout_seconds, s.pdf_max_workers, s.pdf_queue_wait_seconds)
        size = len(data)
        data = b""  # the PDF itself is not needed any more
        if out is None:
            _refuse(status.HTTP_503_SERVICE_UNAVAILABLE, "Concept Desk is reading other PDFs right now. Try again in a minute.", taken)
        assert out is not None
        log.info("pdf read: bytes=%d pages=%d read=%d timed_out=%s crashed=%s seconds=%.1f worker_peak_mb=%s error=%s", size,
                 out.page_count, len(out.pages), out.timed_out, out.crashed, time.monotonic() - t0, out.stats.get("peak_memory_mb"),
                 out.error[0] if out.error else "-")
        if out.error:
            code = 413 if out.error[0] == "too_many_pages" else 422
            raise HTTPException(code, out.error[1])
        if not out.pages:
            if out.timed_out:
                raise HTTPException(422, "Reading this PDF took too long, so it was stopped. Try a shorter or simpler PDF.")
            raise HTTPException(422, "This file could not be read. It may be damaged or use PDF features we can't read.")
        return _result(out, filename, desk, time.monotonic() - t0)
    finally:
        _busy.discard(desk)
        del data


def _result(out: worker.Outcome, filename: str, desk: str, seconds: float) -> UploadOut:
    s = get_settings()
    ocr_on = find_tesseract(s.tesseract_cmd) is not None
    pages: list[PageOut] = []
    visuals: list[VisualOut] = []
    raw_visuals: list[dict] = []
    for p in out.pages:
        pages.append(PageOut(page=p["page"], kind=p["kind"], text=p["text"], notes=p["notes"]))
        for v in p["visuals"]:
            preview = "data:image/jpeg;base64," + base64.b64encode(v["preview"]).decode() if v.get("preview") else None
            vo = VisualOut(id=v["id"], page=v["page"], kind=v["kind"], area_pct=v["area_pct"], status=v["status"], reason=v["reason"],
                           ocr_text=v.get("ocr_text") or v.get("text_inside") or "", ocr_words=v.get("ocr_words", 0),
                           ai_candidate=v["ai_candidate"], preview=preview, preview_note=v.get("preview_note"))
            visuals.append(vo)
            raw_visuals.append(vo.model_dump())
    limitations: list[str] = []
    read = {p.page for p in pages}
    missing = [n for n in range(1, out.page_count + 1) if n not in read]
    if missing:
        why = "reading the PDF took longer than the time limit" if out.timed_out else "the reader stopped unexpectedly"
        limitations.append(f"{drafting.page_list(missing).capitalize()} could not be processed because {why}. "
                           "Their content is not in the extracted text: add anything important yourself.")
        pages += [PageOut(page=n, kind="not_processed", text="", notes=[f"Not processed: {why}."]) for n in missing]
    if not any(p.text for p in pages) and not any(v.status != "decorative_skipped" for v in visuals):
        raise HTTPException(422,
                            "No readable text or pictures were found in this PDF. If it is a scan, check that the pages are not blank.")
    if not ocr_on and any(v.reason.startswith("not read by OCR") or "OCR is not installed" in v.reason for v in visuals):
        limitations.append("OCR is not available on this server, so text inside pictures and scanned pages was not read. "
                           "Those visuals are flagged below.")
    if visuals:
        limitations.append("Which pictures are decorative and which need an AI reading is decided by simple rules (size, repetition, "
                           "position). They can be wrong: review the skipped visuals below.")
    if ocr_on:
        limitations.append("OCR reads English only and can misread small, stylised or handwritten text.")
    needs = [v for v in visuals if v.status == "needs_ai"]
    if needs:
        limitations.append(f"{len(needs)} visual{'s' if len(needs) != 1 else ''} (charts, diagrams, photos or screenshots) "
                           "can only be described by an image-capable AI model. Until then they are not interpreted.")

    first_lines = next((p.get("lines") or [] for p in out.pages if p["page"] == 1), [])
    shape = {p["page"]: p.get("landscape") for p in out.pages}
    draft = drafting.local_draft([{**p.model_dump(), "landscape": bool(shape.get(p.page))} for p in pages], raw_visuals, first_lines)
    ticket = secrets.token_urlsafe(24)
    now = time.time()
    _prune(now)
    _tickets[ticket] = Ticket(desk=desk, expires=now + s.pdf_ticket_minutes * 60, page_count=out.page_count,
                              pages={p.page: _sha(p.text) for p in pages},
                              visuals={v.id: _visual_digest(v.page, v.kind, v.ocr_text, v.preview) for v in visuals},
                              candidates=[v.id for v in needs])
    return UploadOut(ticket=ticket, ticket_expires_minutes=s.pdf_ticket_minutes, filename=filename, page_count=out.page_count,
                     pages=pages, visuals=visuals, draft=draft, limitations=limitations, ocr_available=ocr_on,
                     seconds=round(seconds, 1))


def _decode_preview(preview: str, max_pixels: int) -> bytes:
    """A preview this server made: a JPEG data URL. Anything else is refused."""
    prefix = "data:image/jpeg;base64,"
    if not preview.startswith(prefix):
        raise ValueError("not a JPEG preview")
    try:
        raw = base64.b64decode(preview[len(prefix):], validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("not base64") from None
    from PIL import Image as PILImage

    with PILImage.open(io.BytesIO(raw)) as im:
        if im.format != "JPEG" or im.width * im.height > max_pixels:
            raise ValueError("not a small JPEG")
        im.verify()
    return raw


@router.post("/draft", response_model=DraftResult)
async def draft_with_ai(request: Request, desk: str = Depends(desk_session)) -> DraftResult:
    s = get_settings()
    body = DraftIn.model_validate_json(await _read_body(request, DRAFT_MAX_BYTES, "The request"))
    if not body.consent or body.consent_version != CONSENT_VERSION:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Your consent is needed before anything is sent to an AI provider.")

    async with _tickets_lock:  # one draft per ticket, even with two requests at once
        _prune(time.time())
        t = _tickets.get(body.ticket)
        if t is None or not secrets.compare_digest(t.desk, desk):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "This upload has expired or was already drafted. Upload the PDF again.")
        del _tickets[body.ticket]

    def give_back() -> None:
        _tickets[body.ticket] = t

    # Only content that came from this upload, unchanged.
    sent_pages = {p.page: p.text for p in body.pages}
    if set(sent_pages) != set(t.pages) or any(_sha(sent_pages[n]) != h for n, h in t.pages.items()):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The extracted text does not match the upload. Upload the PDF again.")
    vis = {v.id: v for v in body.visuals}
    if any(vid not in t.visuals or _visual_digest(v.page, v.kind, v.ocr_text, v.preview) != t.visuals[vid] for vid, v in vis.items()):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The visuals do not match the upload. Upload the PDF again.")
    include = list(dict.fromkeys(i for i in body.include_visuals if i in vis and vis[i].preview))

    providers: list[LLMProvider] = configured_providers(s) if s.llm_provider.lower() != "none" else []
    if not providers:
        give_back()
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "No AI model is configured on this server. Your local draft is unchanged.")
    vision = [p for p in providers if p.supports_images(p.model_for("pdf_draft"))]

    flags: dict[str, str] = {}  # visual id -> why it was not interpreted
    for vid in include[s.pdf_max_vision_images:]:
        flags[vid] = f"not sent: at most {s.pdf_max_vision_images} pictures are sent to the AI model for one PDF"
    include = include[: s.pdf_max_vision_images]
    images: list[Image] = []
    ids: list[str] = []
    for vid in include:
        try:
            images.append(Image("image/jpeg", _decode_preview(vis[vid].preview or "", 1600 * 1600)))
            ids.append(vid)
        except Exception:
            flags[vid] = "not sent: its preview could not be checked"
    if images and not vision:
        for vid in ids:
            flags[vid] = "not interpreted: no image-capable AI model is configured on this server"
        images, ids = [], []

    pages = [{"page": n, "text": sent_pages[n]} for n in sorted(sent_pages)]
    visuals = [v.model_dump() for v in body.visuals]
    prompt, sent, unsent = drafting.build_prompt(pages, visuals, ids, s.pdf_max_prompt_chars)
    reserve = drafting.estimate_tokens(prompt, len(images))
    if not limits.reserve_pdf_tokens(reserve):
        give_back()
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Today's AI budget for PDFs is used up. Your local draft is unchanged; "
                            "try the AI draft again tomorrow.")

    used = 0
    result = None
    provider_label = None
    failures: list[str] = []
    try:
        if images:
            llm = FallbackLLM(vision)
            llm.private = True
            try:
                result = await llm.generate(drafting.DRAFT_SYSTEM, prompt, drafting.LLMPdfDraft, task="pdf_draft", images=images)
                provider_label = _who(llm)
            except LLMError as exc:
                failures.append(f"image-capable models: {exc}")
                for vid in ids:
                    flags[vid] = "not interpreted: every image-capable AI model failed"
            used += sum(c.total_tokens for c in llm.calls)
            _count_tokens(llm)
        if result is None:
            ids_text: list[str] = []
            prompt_text, sent, unsent = drafting.build_prompt(pages, visuals, ids_text, s.pdf_max_prompt_chars)
            llm = FallbackLLM(providers)
            llm.private = True
            try:
                result = await llm.generate(drafting.DRAFT_SYSTEM, prompt_text, drafting.LLMPdfDraft, task="pdf_draft")
                provider_label = _who(llm)
                ids = []
            except LLMError as exc:
                failures.append(f"text models: {exc}")
            used += sum(c.total_tokens for c in llm.calls)
            _count_tokens(llm)
    except SecureClientError as exc:
        log_safely(log, "stage=pdf_draft kind=secure_connection_initialization", exc)
        raise HTTPException(503, "The AI draft could not open a secure connection. "
                            "Your locally extracted text and draft are unchanged.") from None
    finally:
        limits.settle_pdf_tokens(reserve, used)
        stats.count("pdf_ai_drafts")
    log.info("pdf draft: pages_sent=%d pages_unsent=%d images=%d tokens=%d ok=%s", len(sent), len(unsent), len(ids), used, result is not None)
    if result is None:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "The AI draft failed (" + "; ".join(failures) + "). "
                            "Your locally extracted text and draft are unchanged.")

    draft, readings = drafting.validate_ai(result, page_count=t.page_count, sent_pages=sent, picture_ids=ids,
                                           source_text=drafting.source_text(pages, visuals))
    draft.provider = provider_label
    limitations: list[str] = []
    if unsent:
        limitations.append(f"{drafting.page_list(unsent).capitalize()} were not sent to the AI model, because the document is longer "
                           f"than {s.pdf_max_prompt_chars:,} characters. Their text is still under 'Extracted text'.")
    if failures:
        limitations.append("Some AI requests failed: " + "; ".join(failures) + ".")
    draft.flags.append("Drafted by an AI model from your PDF: check every field before you start the research.")

    out_visuals: list[VisualOut] = []
    for vid in list(dict.fromkeys(include + list(flags))):
        v = vis[vid]
        status_, reading = readings.get(vid, ("not_interpreted", None))
        reason = flags.get(vid) or ("described by the AI model" if status_ == "interpreted_by_ai" else "the AI model could not read it")
        out_visuals.append(VisualOut(id=vid, page=v.page, kind=v.kind if v.kind in ("image", "drawing", "page_scan") else "image",  # type: ignore[arg-type]
                                     area_pct=0, status=status_ if vid not in flags else "not_interpreted", reason=reason,
                                     ocr_text=v.ocr_text, ai_reading=reading))
    return DraftResult(draft=draft, visuals=out_visuals, limitations=limitations)


def _count_tokens(llm) -> None:
    """Tokens per provider for the statistics: every real attempt, failed ones and fallbacks included."""
    for c in llm.calls:
        if c.outcome not in ("cached", "shared"):
            stats.count(f"tokens:{c.provider}", c.total_tokens)


def _who(llm: FallbackLLM) -> str | None:
    ok = [c for c in llm.calls if c.outcome == "ok"]
    return f"{ok[-1].provider} ({ok[-1].model})" if ok else None
