"""Analysis, idea and report endpoints."""

from __future__ import annotations

import asyncio
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from .. import cache, limits, stats
from ..config import get_settings
from ..db import Analysis, Idea, SearchLog, SourceRow, get_db, session_scope, utcnow
from ..http import SecureClientError, log_safely
from ..llm.client import LLMClient
from ..ratelimit import RateLimiter
from ..report.brief import with_brief
from ..report.notices import EVIDENCE_ONLY, OUTDATED, is_outdated, with_notices
from ..report.exports import Busy, exports
from ..report.pdf import render_pdf
from ..research.pipeline import ResearchPipeline, research_failure
from ..schemas import (AnalysisIn, AnalysisOut, AnalysisSummary, BookmarkIn, DeskDeletedOut, IdeaIn, ProgressEvent, Report,
                       RerunIn, SessionOut)
from ..session import desk_session

log = logging.getLogger("concept_desk.api")
router = APIRouter(prefix="/api", tags=["analyses"])

# The old browser-made desk id: a random (version 4) UUID. Only read once, to move a desk to
# a cookie in development; short or made-up ones are refused.
DESK_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
MIN_DIFFERENT_DIGITS = 8  # a random id has fewer than this about once in a hundred thousand
_limiter: RateLimiter | None = None
_ip_limiter: RateLimiter | None = None
_pdf_limiter = RateLimiter(60, 3600)
_tasks: dict[str, asyncio.Task] = {}  # running analyses by id

# Tests replace this to inject fake adapters / LLMs.
pipeline_factory = ResearchPipeline


def _network_limiter() -> RateLimiter:
    global _ip_limiter
    if _ip_limiter is None:
        _ip_limiter = RateLimiter(get_settings().rate_limit_analyses_per_hour * 5, 3600)  # a college can share one address
    return _ip_limiter


def limiter() -> RateLimiter:
    global _limiter
    if _limiter is None:
        _limiter = RateLimiter(get_settings().rate_limit_analyses_per_hour, 3600)
    return _limiter


def _hourly(desk: str, request: Request) -> None:
    """Per browser, and per network too, because anyone can get a new browser cookie. Behind the
    website's /api forward every request comes from the forwarder, so the network check is skipped
    there and the daily limits for everyone together stand in for it."""
    if get_settings().rate_limit_analyses_per_hour == 0:
        return  # Only this hourly check. Daily, token and concurrency limits still run.
    # Network first, so that inventing browser ids cannot fill up memory.
    checks = [(limiter(), f"desk|{desk}")]
    if get_settings().network_limits_on:
        checks.insert(0, (_network_limiter(), f"ip|{limits.client_ip(request)}"))
    for lim, key in checks:
        ok, retry = lim.check(key)
        if not ok:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, f"Too many analyses this hour. Try again in {retry // 60 + 1} minutes.",
                                headers={"Retry-After": str(retry)})


def legacy_desk_id(value: str) -> str | None:
    """A well-formed old desk id, or None."""
    value = value.strip().lower()
    if not DESK_RE.fullmatch(value) or len(set(value) - {"-"}) < MIN_DIFFERENT_DIGITS:
        return None
    return value


desk_id = desk_session  # every private endpoint depends on this


# ------------------------------------------------------------------ serialisation


def _idea_in(idea: Idea) -> IdeaIn:
    return IdeaIn.model_construct(
        title=idea.title, description=idea.description, problem=idea.problem, audience=idea.audience,
        solution=idea.solution, category=idea.category, tech_preferences=idea.tech_preferences, pdf_notes=idea.pdf_notes,
    )


def _headline(a: Analysis) -> str | None:
    rep = a.report or {}
    if rep and is_outdated(rep):
        return f"{OUTDATED}. Run it again to update it."
    if rep.get("mode") == "evidence_only":
        return f"{EVIDENCE_ONLY}."
    for c in rep.get("executive_summary") or []:
        return c.get("text")
    return None


def summary(a: Analysis) -> AnalysisSummary:
    return AnalysisSummary(
        id=a.id, idea_id=a.idea_id, title=a.idea.title, category=a.idea.category, status=a.status,  # type: ignore[arg-type]
        stage=a.stage, mode=a.mode, bookmarked=a.idea.bookmarked, created_at=a.created_at,
        completed_at=a.completed_at, headline=_headline(a),
    )


def full(a: Analysis) -> AnalysisOut:
    return AnalysisOut(
        **summary(a).model_dump(),
        idea=_idea_in(a.idea),
        progress=[ProgressEvent(**p) for p in (a.progress or [])],
        error=a.error,
        report=with_brief(with_notices(Report.model_validate(a.report))) if a.report else None,
    )


def _get_owned(db: Session, analysis_id: str, desk: str) -> Analysis:
    a = db.get(Analysis, analysis_id)
    if not a or a.desk_id != desk:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Analysis not found")
    return a


# ------------------------------------------------------------------ background run


async def _commit(db: Session) -> None:
    """Commit a run's progress. A remote database (Postgres) is written from a worker thread, so a slow network
    round trip never holds up other requests; local SQLite is fast and is written in place (it allows one writer)."""
    if db.get_bind().dialect.name == "sqlite":
        db.commit()
    else:
        await asyncio.to_thread(db.commit)


_STAGE_LABELS = {
    "initialise": "preparing research", "understand": "planning searches",
    "search": "retrieving sources", "verify": "checking source links",
    "interpret": "interpreting evidence", "assess": "comparing solutions",
    "synthesise": "writing the report", "validate": "validating the report",
    "save": "saving the report",
}


def _failure(exc: Exception, stage: str) -> tuple[str, str]:
    label = _STAGE_LABELS.get(stage, "processing the report")
    if isinstance(exc, SecureClientError):
        return ("secure_connection_initialization",
                f"Research stopped while {label}. The service could not initialise a secure connection. "
                "Your idea is saved. The service configuration needs to be checked before retrying.")
    if isinstance(exc, TimeoutError):
        return "research_timeout", f"The research took too long while {label}. Please try again."
    kind = {"save": "persistence_failed", "validate": "report_validation_failed"}.get(stage, "unexpected_internal_error")
    return kind, f"The research run stopped unexpectedly while {label}. No report was saved."


async def _run_analysis(analysis_id: str, force_refresh: bool = False) -> None:
    db = session_scope()
    pipe = None
    fingerprint = None
    current_stage = "initialise"
    started = time.monotonic()
    try:
        a = db.get(Analysis, analysis_id)
        if not a:
            return
        fingerprint = cache.idea_fingerprint(a.idea)
        idea = IdeaIn.model_validate(_idea_in(a.idea).model_dump())
        a.status = "running"
        a.progress = []
        db.commit()

        async def progress(stage: str, st: str, message: str) -> None:
            nonlocal current_stage
            current_stage = stage
            ev = {"stage": stage, "status": st, "message": message, "at": datetime.now(timezone.utc).isoformat()}
            a.progress = [*(a.progress or []), ev]
            a.stage = stage
            await _commit(db)

        pipe = pipeline_factory(progress=progress)
        pipe.force_refresh = force_refresh
        if get_settings().limits_on and not limits.tokens_left():
            pipe.llm = LLMClient()
            why = "today's shared allowance for the language model is used up"
            pipe.notes.append(why[0].upper() + why[1:] + ", so this report was written from evidence-only templates.")
            pipe.notices.append(why)
        report = await asyncio.wait_for(pipe.run(idea), get_settings().report_max_seconds)
        current_stage = "save"
        failure = research_failure(report)
        if failure:
            # Never present a zero-source investigation as a completed report.
            for r in report.limitations.searches:
                db.add(SearchLog(analysis_id=a.id, provider=r.provider, query=r.query, status=r.status,
                                 result_count=r.result_count, error=r.error, duration_ms=r.duration_ms))
            a.status = "failed"
            a.stage = "search"
            a.error = failure
            a.report = None
            a.completed_at = utcnow()
            db.commit()
            log.warning("analysis failed id=%s: no sources were kept", a.id)
            stats.count("reports_failed")
            return
        a.report = report.model_dump(mode="json")
        a.mode = report.mode
        a.status = "completed"
        a.stage = "done"
        a.completed_at = utcnow()
        for s in report.sources:
            db.add(SourceRow(analysis_id=a.id, source_id=s.id, type=s.type, provider=s.provider, title=s.title, url=s.url,
                             retrieved_at=s.retrieved_at, verification=s.verification, verification_note=s.verification_note,
                             excerpt=s.excerpt, metadata_json=s.metadata))
        for r in report.limitations.searches:
            db.add(SearchLog(analysis_id=a.id, provider=r.provider, query=r.query, status=r.status,
                             result_count=r.result_count, error=r.error, duration_ms=r.duration_ms))
        await _commit(db)
        log.info("analysis completed id=%s mode=%s sources=%d", a.id, report.mode, len(report.sources))
        stats.count("reports_completed")
        stats.count("report_ms_total", int((time.monotonic() - started) * 1000))
    except Exception as exc:  # report the failure; never fabricate a report
        db.rollback()
        a = db.get(Analysis, analysis_id)
        if a:
            kind, message = _failure(exc, current_stage)
            elapsed = int((time.monotonic() - started) * 1000)
            log_safely(log, f"analysis failed id={analysis_id} stage={current_stage} kind={kind} elapsed_ms={elapsed}", exc)
            a.status = "failed"
            a.stage = current_stage
            a.error = message
            a.completed_at = utcnow()
            db.commit()
            stats.count("reports_failed")
    finally:
        llm = getattr(pipe, "llm", None)
        used = llm.generation() if llm else None
        db.close()
        if fingerprint:
            _forget_if_deleted(analysis_id, fingerprint)
        try:
            limits.add_tokens(used.total_tokens if used else 0)
            for call in (used.calls if used else []):
                if call.outcome not in ("cached", "shared"):  # every real attempt, failed ones and fallbacks included
                    stats.count(f"tokens:{call.provider}", call.total_tokens)
        except Exception as exc:  # noqa: BLE001 - counting must never break a report
            log_safely(log, "could not count tokens", exc)


def _forget_if_deleted(analysis_id: str, fingerprint: str) -> None:
    """A run can save model answers after its analysis was deleted; remove them once it stops."""
    db = session_scope()
    try:
        gone = db.get(Analysis, analysis_id) is None
    except Exception:  # noqa: BLE001
        gone = True
    finally:
        db.close()
    if gone:
        cache.forget_idea(fingerprint)


def _capacity() -> None:
    """At most MAX_CONCURRENT_REPORTS researched at once on this server (memory, provider limits). Asked before
    any daily allowance is taken, so a busy answer costs the visitor nothing."""
    running = sum(1 for t in _tasks.values() if not t.done())
    if running >= max(1, get_settings().max_concurrent_reports):
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "Concept Desk is researching other ideas right now. Please try again in a minute; "
                            "your saved reports are still available.", headers={"Retry-After": "60"})


def start_background(analysis_id: str, force_refresh: bool = False) -> None:
    task = asyncio.get_running_loop().create_task(_run_analysis(analysis_id, force_refresh))
    _tasks[analysis_id] = task
    task.add_done_callback(lambda _t: _tasks.pop(analysis_id, None))


def _stop(analysis_id: str) -> None:
    task = _tasks.get(analysis_id)
    if task and not task.done():
        task.cancel()


def _delete_ideas(db: Session, ideas: list[Idea]) -> tuple[int, int]:
    """Delete ideas with all their analyses, stop their runs and forget their saved answers."""
    fingerprints, n = set(), 0
    for idea in ideas:
        fingerprints.add(cache.idea_fingerprint(idea))
        for a in idea.analyses:
            _stop(a.id)
            exports.forget(a.id)
            n += 1
        db.delete(idea)
    db.commit()
    for f in fingerprints:
        cache.forget_idea(f)
    return len(ideas), n


def _already_running(db: Session, desk: str, idea: IdeaIn | Idea) -> Analysis | None:
    """This desk's unfinished analysis of the same idea, so a double click costs nothing."""
    wanted = cache.idea_fingerprint(idea)
    rows = db.scalars(select(Analysis).where(Analysis.desk_id == desk, Analysis.status.in_(["queued", "running"]))).all()
    return next((a for a in rows if cache.idea_fingerprint(a.idea) == wanted), None)


# ------------------------------------------------------------------ routes


@router.post("/analyses", response_model=AnalysisOut, status_code=status.HTTP_202_ACCEPTED)
async def create_analysis(body: AnalysisIn, request: Request, response: Response, desk: str = Depends(desk_id),
                          db: Session = Depends(get_db)) -> AnalysisOut:
    running = _already_running(db, desk, body)
    if running:
        response.headers["Location"] = f"/api/analyses/{running.id}"
        return full(running)
    _hourly(desk, request)
    _capacity()
    limits.take_report(db, desk, request)
    stats.count("reports_started")
    stats.browser_started(desk)
    idea = Idea(desk_id=desk, **body.model_dump(exclude={"force_refresh"}))
    db.add(idea)
    db.flush()
    a = Analysis(idea_id=idea.id, desk_id=desk, status="queued", progress=[])
    db.add(a)
    db.commit()
    db.refresh(a)
    start_background(a.id, body.force_refresh)
    response.headers["Location"] = f"/api/analyses/{a.id}"
    return full(a)


@router.get("/analyses", response_model=list[AnalysisSummary])
def list_analyses(desk: str = Depends(desk_id), db: Session = Depends(get_db),
                  q: str | None = Query(None, max_length=100), bookmarked: bool | None = None,
                  limit: int = Query(50, ge=1, le=200)) -> list[AnalysisSummary]:
    stmt = select(Analysis).join(Idea).where(Analysis.desk_id == desk)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Idea.title.ilike(like), Idea.description.ilike(like)))
    if bookmarked is not None:
        stmt = stmt.where(Idea.bookmarked == bookmarked)
    rows = db.scalars(stmt.order_by(Analysis.created_at.desc()).limit(limit)).all()
    return [summary(a) for a in rows]


@router.get("/analyses/{analysis_id}", response_model=AnalysisOut)
def get_analysis(analysis_id: str, desk: str = Depends(desk_id), db: Session = Depends(get_db)) -> AnalysisOut:
    return full(_get_owned(db, analysis_id, desk))


@router.post("/analyses/{analysis_id}/rerun", response_model=AnalysisOut, status_code=status.HTTP_202_ACCEPTED)
async def rerun(analysis_id: str, request: Request, body: RerunIn | None = None, desk: str = Depends(desk_id), db: Session = Depends(get_db)) -> AnalysisOut:
    old = _get_owned(db, analysis_id, desk)
    running = _already_running(db, desk, old.idea)
    if running:
        return full(running)
    _hourly(desk, request)
    _capacity()
    limits.take_report(db, desk, request)
    stats.count("reports_started")
    stats.browser_started(desk)
    a = Analysis(idea_id=old.idea_id, desk_id=desk, status="queued", progress=[])
    db.add(a)
    db.commit()
    db.refresh(a)
    start_background(a.id, bool(body and body.force_refresh))
    return full(a)


@router.post("/session", response_model=SessionOut)
def start_session(request: Request, desk: str = Depends(desk_id), db: Session = Depends(get_db),
                  x_desk_id: str | None = Header(None, alias="X-Desk-Id", description="old browser-made desk id, moved once (development only)")) -> SessionOut:
    """Give this browser its session cookie. In development, also move a desk made by an older
    version of the website (an id kept in the page's storage) to the cookie, once."""
    moved = 0
    old = legacy_desk_id(x_desk_id) if x_desk_id and get_settings().desk_migration_on else None
    if old:
        moved = db.execute(update(Analysis).where(Analysis.desk_id == old).values(desk_id=desk)).rowcount or 0
        db.execute(update(Idea).where(Idea.desk_id == old).values(desk_id=desk))
        db.commit()
        if moved:
            log.info("moved %d analyses from an old desk id to a session cookie", moved)
    return SessionOut(migrated=moved, retention_days=max(get_settings().data_retention_days, 0))


@router.delete("/desk", response_model=DeskDeletedOut)
def delete_desk(request: Request, desk: str = Depends(desk_id), db: Session = Depends(get_db)) -> DeskDeletedOut:
    """Delete every idea and report of this browser, stop its runs, and end its session."""
    ideas, analyses = _delete_ideas(db, list(db.scalars(select(Idea).where(Idea.desk_id == desk)).all()))
    request.state.clear_session = True
    return DeskDeletedOut(ideas=ideas, analyses=analyses)


@router.delete("/analyses/{analysis_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_analysis(analysis_id: str, desk: str = Depends(desk_id), db: Session = Depends(get_db)) -> Response:
    a = _get_owned(db, analysis_id, desk)
    idea = a.idea
    fingerprint = cache.idea_fingerprint(idea)
    _stop(a.id)
    exports.forget(a.id)
    db.delete(a)
    db.flush()
    if not idea.analyses:
        db.delete(idea)
    db.commit()
    cache.forget_idea(fingerprint)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/ideas/{idea_id}/bookmark", response_model=AnalysisSummary | None)
def bookmark(idea_id: str, body: BookmarkIn, desk: str = Depends(desk_id), db: Session = Depends(get_db)) -> AnalysisSummary | None:
    idea = db.get(Idea, idea_id)
    if not idea or idea.desk_id != desk:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Idea not found")
    idea.bookmarked = body.bookmarked
    db.commit()
    latest = max(idea.analyses, key=lambda a: a.created_at, default=None)
    return summary(latest) if latest else None


@router.get("/analyses/{analysis_id}/pdf")
def pdf(analysis_id: str, request: Request, view: Literal["deep", "brief"] = "deep", desk: str = Depends(desk_id),
        db: Session = Depends(get_db)) -> Response:
    a = _get_owned(db, analysis_id, desk)
    if a.status != "completed" or not a.report:
        raise HTTPException(status.HTTP_409_CONFLICT, "The report is not ready yet")
    ok, retry = _pdf_limiter.check(limits.client_ip(request) if get_settings().network_limits_on else f"desk|{desk}")
    if not ok:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, f"Too many downloads. Try again in {retry // 60 + 1} minutes.",
                            headers={"Retry-After": str(retry)})
    report = a.report
    version = a.completed_at.isoformat() if a.completed_at else "none"
    try:
        data = exports.get(a.id, f"{version}|{view}", lambda: render_pdf(with_notices(Report.model_validate(report)), view=view))
        stats.count("pdf_exports")
    except Busy:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Many PDFs are being prepared right now. Please try again in a moment.",
                            headers={"Retry-After": "10"}) from None
    slug = re.sub(r"[^a-z0-9]+", "-", a.idea.title.lower()).strip("-")[:40] or "report"
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="concept-desk-{slug}{"-brief" if view == "brief" else ""}.pdf"'})


def mark_interrupted() -> None:
    """On startup, runs that were in flight when the server stopped are marked failed."""
    db = session_scope()
    try:
        for a in db.scalars(select(Analysis).where(Analysis.status.in_(["queued", "running"]))).all():
            a.status = "failed"
            a.error = "The server restarted while this analysis was running. Please run it again."
            a.completed_at = utcnow()
        db.commit()
    finally:
        db.close()


def delete_expired() -> int:
    """Delete analyses older than DATA_RETENTION_DAYS, then ideas of that age left with none, with
    their reports, sources and saved model answers. Returns how many analyses and ideas went."""
    days = get_settings().data_retention_days
    if days <= 0:
        return 0
    cutoff = utcnow() - timedelta(days=days)
    db = session_scope()
    try:
        old = db.scalars(select(Analysis).where(Analysis.created_at < cutoff)).all()
        fingerprints = {cache.idea_fingerprint(a.idea) for a in old}
        for a in old:
            _stop(a.id)
            db.delete(a)
        db.flush()
        empty = list(db.scalars(select(Idea).where(Idea.created_at < cutoff, ~Idea.analyses.any())).all())
        _, _ = _delete_ideas(db, empty)  # commits
        for f in fingerprints:
            cache.forget_idea(f)
        if old or empty:
            log.info("deleted %d analyses and %d ideas older than %d days", len(old), len(empty), days)
        return len(old) + len(empty)
    finally:
        db.close()
