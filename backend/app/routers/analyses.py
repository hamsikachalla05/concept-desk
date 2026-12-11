"""Analysis, idea and report endpoints."""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .. import cache, limits
from ..config import get_settings
from ..db import Analysis, Idea, SearchLog, SourceRow, get_db, session_scope, utcnow
from ..http import log_safely
from ..llm.client import LLMClient
from ..ratelimit import RateLimiter
from ..report.notices import EVIDENCE_ONLY, OUTDATED, is_outdated, with_notices
from ..report.pdf import render_pdf
from ..research.pipeline import ResearchPipeline, research_failure
from ..schemas import AnalysisIn, AnalysisOut, AnalysisSummary, BookmarkIn, IdeaIn, ProgressEvent, Report, RerunIn

log = logging.getLogger("concept_desk.api")
router = APIRouter(prefix="/api", tags=["analyses"])

# A random (version 4) UUID, as browsers make them. The id is all that protects a desk, so
# short or made-up ones are refused.
DESK_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
MIN_DIFFERENT_DIGITS = 8  # a random id has fewer than this about once in a hundred thousand
_limiter: RateLimiter | None = None
_ip_limiter: RateLimiter | None = None
_pdf_limiter = RateLimiter(60, 3600)
_tasks: set[asyncio.Task] = set()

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
    """Per browser, and per network too, because anyone can make a new browser id."""
    # Network first, so that inventing browser ids cannot fill up memory.
    checks = [(_network_limiter(), f"ip|{limits.client_ip(request)}"), (limiter(), f"desk|{desk}")]
    for lim, key in checks:
        ok, retry = lim.check(key)
        if not ok:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, f"Too many analyses this hour. Try again in {retry // 60 + 1} minutes.",
                                headers={"Retry-After": str(retry)})


def desk_id(x_desk_id: str = Header(..., alias="X-Desk-Id", description="Anonymous per-browser desk id")) -> str:
    x_desk_id = x_desk_id.lower()
    if not DESK_RE.fullmatch(x_desk_id) or len(set(x_desk_id) - {"-"}) < MIN_DIFFERENT_DIGITS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid X-Desk-Id header")
    return x_desk_id


# ------------------------------------------------------------------ serialisation


def _idea_in(idea: Idea) -> IdeaIn:
    return IdeaIn.model_construct(
        title=idea.title, description=idea.description, problem=idea.problem, audience=idea.audience,
        solution=idea.solution, category=idea.category, tech_preferences=idea.tech_preferences,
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
        report=with_notices(Report.model_validate(a.report)) if a.report else None,
    )


def _get_owned(db: Session, analysis_id: str, desk: str) -> Analysis:
    a = db.get(Analysis, analysis_id)
    if not a or a.desk_id != desk:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Analysis not found")
    return a


# ------------------------------------------------------------------ background run


async def _run_analysis(analysis_id: str, force_refresh: bool = False) -> None:
    db = session_scope()
    pipe = None
    try:
        a = db.get(Analysis, analysis_id)
        if not a:
            return
        idea = IdeaIn.model_validate(_idea_in(a.idea).model_dump())
        a.status = "running"
        a.progress = []
        db.commit()

        async def progress(stage: str, st: str, message: str) -> None:
            ev = {"stage": stage, "status": st, "message": message, "at": datetime.now(timezone.utc).isoformat()}
            a.progress = [*(a.progress or []), ev]
            a.stage = stage
            db.commit()

        pipe = pipeline_factory(progress=progress)
        pipe.force_refresh = force_refresh
        if get_settings().limits_on and not limits.tokens_left():
            pipe.llm = LLMClient()
            why = "today's shared allowance for the language model is used up"
            pipe.notes.append(why[0].upper() + why[1:] + ", so this report was written from evidence-only templates.")
            pipe.notices.append(why)
        report = await asyncio.wait_for(pipe.run(idea), get_settings().report_max_seconds)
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
        db.commit()
        log.info("analysis completed id=%s mode=%s sources=%d", a.id, report.mode, len(report.sources))
    except Exception as exc:  # report the failure; never fabricate a report
        log_safely(log, f"analysis failed id={analysis_id}", exc)
        db.rollback()
        a = db.get(Analysis, analysis_id)
        if a:
            a.status = "failed"
            a.error = "The research took too long and was stopped. Please try again." if isinstance(exc, TimeoutError) else "The research run stopped unexpectedly. No partial report was produced. Please try again."
            a.completed_at = utcnow()
            db.commit()
    finally:
        llm = getattr(pipe, "llm", None)
        used = llm.generation() if llm else None
        db.close()
        try:
            limits.add_tokens(used.total_tokens if used else 0)
        except Exception as exc:  # noqa: BLE001 - counting must never break a report
            log_safely(log, "could not count tokens", exc)


def start_background(analysis_id: str, force_refresh: bool = False) -> None:
    task = asyncio.get_running_loop().create_task(_run_analysis(analysis_id, force_refresh))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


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
    limits.take_report(db, desk, request)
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
    limits.take_report(db, desk, request)
    a = Analysis(idea_id=old.idea_id, desk_id=desk, status="queued", progress=[])
    db.add(a)
    db.commit()
    db.refresh(a)
    start_background(a.id, bool(body and body.force_refresh))
    return full(a)


@router.delete("/analyses/{analysis_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_analysis(analysis_id: str, desk: str = Depends(desk_id), db: Session = Depends(get_db)) -> Response:
    a = _get_owned(db, analysis_id, desk)
    idea = a.idea
    fingerprint = cache.idea_fingerprint(idea)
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
def pdf(analysis_id: str, request: Request, desk: str = Depends(desk_id), db: Session = Depends(get_db)) -> Response:
    a = _get_owned(db, analysis_id, desk)
    if a.status != "completed" or not a.report:
        raise HTTPException(status.HTTP_409_CONFLICT, "The report is not ready yet")
    ok, retry = _pdf_limiter.check(limits.client_ip(request))
    if not ok:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, f"Too many downloads. Try again in {retry // 60 + 1} minutes.",
                            headers={"Retry-After": str(retry)})
    data = render_pdf(with_notices(Report.model_validate(a.report)))
    slug = re.sub(r"[^a-z0-9]+", "-", a.idea.title.lower()).strip("-")[:40] or "report"
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="concept-desk-{slug}.pdf"'})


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
