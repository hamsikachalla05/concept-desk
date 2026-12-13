"""Concept Desk API."""

from __future__ import annotations

import asyncio
import base64
import secrets
import json
import logging
import time
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import cache
from .config import get_settings
from .db import init_db
from .http import log_safely
from .llm.providers import all_providers
from .llm.router import health as llm_health
from .report.brief import with_brief
from .report.pdf import render_pdf
from .research.pipeline import default_adapters
from . import stats
from .routers import admin, analyses, uploads
from .uploads import worker as upload_worker
from .schemas import CapabilityOut, HealthOut, Report
from .session import apply_cookie, check_origin

VERSION = "1.0.0"
DEMO_PATH = Path(__file__).resolve().parents[2] / "shared" / "demo-report.json"
DEMO_FALLBACK = Path(__file__).resolve().parent / "assets" / "demo-report.json"

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"
logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
# httpx logs full request URLs, which carry search queries and sometimes keys.
for _name in ("httpx", "httpcore", "uvicorn.access"):  # access_log below covers the last, without query strings
    logging.getLogger(_name).setLevel(logging.WARNING)
log = logging.getLogger("concept_desk")


def _file_logging() -> None:
    """Also write logs to backend/logs/concept-desk.log so failures survive a closed window."""
    if get_settings().app_env == "test":
        return
    from logging.handlers import RotatingFileHandler

    log_dir = Path(__file__).resolve().parents[1] / "logs"
    try:
        log_dir.mkdir(exist_ok=True)
        h = RotatingFileHandler(log_dir / "concept-desk.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    except OSError:
        return
    h.setFormatter(logging.Formatter(LOG_FORMAT))
    h.setLevel(logging.INFO)
    root = logging.getLogger()
    if not any(isinstance(x, RotatingFileHandler) for x in root.handlers):
        root.addHandler(h)


_file_logging()


def clean_up() -> None:
    """Remove expired saved answers and searches, and ideas and reports past their retention."""
    cache.purge_expired()
    try:
        analyses.delete_expired()
    except Exception as exc:  # noqa: BLE001 - try again next time
        log_safely(log, "could not delete old ideas", exc)


async def _clean_up_now_and_then() -> None:
    while True:
        await asyncio.sleep(max(get_settings().cleanup_interval_hours, 0.1) * 3600)
        await asyncio.to_thread(clean_up)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    analyses.mark_interrupted()
    clean_up()
    upload_worker.sweep_stale()  # temporary folders left by a PDF worker that was killed
    s = get_settings()
    log.info("Concept Desk API %s starting (env=%s, llm=%s)", VERSION, s.app_env, "on" if s.llm_enabled else "off")
    if s.limits_on:
        if s.database_url.startswith("sqlite"):
            log.warning("Public limits are on but DATABASE_URL is SQLite: if this host's disk is temporary, reports and daily counts are lost at every restart.")
        if s.behind_vercel_forward:
            log.info("BEHIND_VERCEL_FORWARD is on: limits per network are off; limits per browser and for everyone together apply.")
        elif s.trusted_proxy_hops == 0:
            log.warning("TRUSTED_PROXY_HOPS is 0: behind a proxy, every visitor counts as one network. See docs/DEPLOYMENT.md.")
    if not s.is_local and not s.session_cookie_secure_on:
        log.warning("SESSION_COOKIE_SECURE is off outside development: session cookies can travel over plain HTTP.")
    if s.desk_migration_on and not s.is_local:
        log.warning("ALLOW_DESK_MIGRATION is on outside development: anyone holding an old desk id can claim that desk.")
    cleaner = asyncio.create_task(_clean_up_now_and_then())
    try:
        yield
    finally:
        cleaner.cancel()


app = FastAPI(
    title="Concept Desk API",
    version=VERSION,
    description="Evidence-first idea research. Every factual claim in a report cites a retrieved source id.",
    lifespan=lifespan,
)

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,  # the session cookie; only for the origins listed in CORS_ORIGINS
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-Desk-Id", "X-Filename"],
    expose_headers=["Location", "Retry-After", "Content-Disposition"],
)


# The API serves only JSON and PDFs, so its pages may run nothing and may not be framed.
API_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
}


@app.middleware("http")
async def access_log(request: Request, call_next):
    # No provider metadata, session creation or DB work on the host's liveness probe.
    if request.url.path == "/healthz" and request.method in ("HEAD", "GET"):
        return Response(status_code=204, headers={"Cache-Control": "no-store"})
    settings = get_settings()
    password = settings.beta_password
    if not settings.is_local or password:
        headers = {**API_HEADERS, "Cache-Control": "private, no-store"}
        if not password or len(password) < 24 or not password.isascii() or not password.isprintable() or " " in password:
            return Response(status_code=503, headers=headers)
        expected = b"Basic " + base64.b64encode(("beta:" + password).encode("ascii"))
        supplied = request.headers.getlist("authorization")
        if len(supplied) != 1 or not secrets.compare_digest(supplied[0].encode("latin1"), expected):
            headers["WWW-Authenticate"] = 'Basic realm="Concept Desk beta"'
            return Response(status_code=401, headers=headers)
    t0 = time.perf_counter()
    try:
        check_origin(request)
    except HTTPException as exc:
        log.info("%s %s refused: origin not allowed", request.method, request.url.path)
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=API_HEADERS)
    try:
        response = await call_next(request)
    except Exception as exc:
        log_safely(log, f"unhandled error on {request.method} {request.url.path}", exc)
        return JSONResponse({"detail": "Something went wrong on our side."}, status_code=500)
    apply_cookie(request, response)
    if response.status_code in (429, 503) and request.url.path.startswith("/api/"):
        # counts only; a busy server (503) or a used-up allowance or budget (429)
        stats.count("rejected_capacity" if response.status_code == 503 else "rejected_quota")
    response.headers["X-Content-Type-Options"] = "nosniff"
    if request.url.path.startswith("/api/"):  # not /docs, which loads its own scripts
        response.headers.update(API_HEADERS)
    if request.url.path.startswith("/api/") and not request.url.path.startswith(("/api/demo", "/api/health")):
        response.headers["Cache-Control"] = "no-store"  # private to one desk
    if request.url.path != "/api/health":
        log.info("%s %s %s %.0fms", request.method, request.url.path, response.status_code, (time.perf_counter() - t0) * 1000)
    return response


app.include_router(analyses.router)
app.include_router(uploads.router)
app.include_router(admin.router)


@app.get("/api/health", response_model=HealthOut, tags=["meta"])
def health() -> HealthOut:
    s = get_settings()
    models = []
    off = s.llm_provider.lower() == "none"
    for p in all_providers(s):
        blocked = llm_health.blocked(p, p.model_for("synthesise")) if p.configured else None
        reason = "Language models are switched off (LLM_PROVIDER=none)." if off else (
            f"{p.key_env} is not set." if not p.configured else (f"Resting: {blocked}." if blocked else None))
        models.append(CapabilityOut(provider=p.name, label=p.label, available=reason is None, reason=reason, required_env=p.key_env))
    # The app only needs one working model, so an unset fallback is not shown as something missing.
    caps = [next((m for m in models if m.available), models[0])] if models else []
    for a in default_adapters():
        ok, reason = a.availability()
        caps.append(CapabilityOut(provider=a.provider, label=a.label, available=ok, reason=reason, required_env=a.required_env))
    return HealthOut(status="ok", version=VERSION, capabilities=caps, llm_providers=models)


@lru_cache
def demo_report() -> Report:
    path = DEMO_PATH if DEMO_PATH.exists() else DEMO_FALLBACK
    if not path.exists():
        raise HTTPException(404, "Demo report is not available")
    return Report.model_validate(json.loads(path.read_text(encoding="utf-8")))


@app.get("/api/demo/report", response_model=Report, tags=["demo"])
def get_demo() -> Report:
    return with_brief(demo_report())


@lru_cache
def demo_pdf(view: str = "deep") -> bytes:
    return render_pdf(demo_report(), view=view)


@app.get("/api/demo/report/pdf", tags=["demo"])
def get_demo_pdf(view: Literal["deep", "brief"] = "deep") -> Response:
    name = "concept-desk-demo-brief.pdf" if view == "brief" else "concept-desk-demo-report.pdf"
    return Response(demo_pdf(view), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}"'})
