"""Concept Desk API."""

from __future__ import annotations

import json
import logging
import time
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import cache
from .config import get_settings
from .db import init_db
from .http import log_safely
from .llm.providers import all_providers
from .llm.router import health as llm_health
from .report.pdf import render_pdf
from .research.pipeline import default_adapters
from .routers import analyses
from .schemas import CapabilityOut, HealthOut, Report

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


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    cache.purge_expired()
    analyses.mark_interrupted()
    s = get_settings()
    log.info("Concept Desk API %s starting (env=%s, llm=%s)", VERSION, s.app_env, "on" if s.llm_enabled else "off")
    if s.limits_on:
        if s.database_url.startswith("sqlite"):
            log.warning("Public limits are on but DATABASE_URL is SQLite: if this host's disk is temporary, reports and daily counts are lost at every restart.")
        if s.trusted_proxy_hops == 0:
            log.warning("TRUSTED_PROXY_HOPS is 0: behind a proxy, every visitor counts as one network. See docs/DEPLOYMENT.md.")
    yield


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
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-Desk-Id"],
    expose_headers=["Location", "Retry-After", "Content-Disposition"],
)


@app.middleware("http")
async def access_log(request: Request, call_next):
    t0 = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as exc:
        log_safely(log, f"unhandled error on {request.method} {request.url.path}", exc)
        return JSONResponse({"detail": "Something went wrong on our side."}, status_code=500)
    response.headers["X-Content-Type-Options"] = "nosniff"
    if request.url.path.startswith("/api/") and not request.url.path.startswith(("/api/demo", "/api/health")):
        response.headers["Cache-Control"] = "no-store"  # private to one desk
    if request.url.path != "/api/health":
        log.info("%s %s %s %.0fms", request.method, request.url.path, response.status_code, (time.perf_counter() - t0) * 1000)
    return response


app.include_router(analyses.router)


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
    return demo_report()


@lru_cache
def demo_pdf() -> bytes:
    return render_pdf(demo_report())


@app.get("/api/demo/report/pdf", tags=["demo"])
def get_demo_pdf() -> Response:
    return Response(demo_pdf(), media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="concept-desk-demo-report.pdf"'})
