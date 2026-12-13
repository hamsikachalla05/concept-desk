"""Aggregate beta statistics, kept in the existing usage table. Counts only: no idea text, report content,
address or cookie is stored. A browser appears only as a one-way hash of its (already hashed) desk id, used
to count unique and returning browsers.

Rows are keyed "stat|YYYY-MM-DD|name" (one counter per day and name) and "stat|first|<hash>" (the day a
browser first started research, as YYYYMMDD). The daily-limit clean-up only removes keys that start with a
date, so these stay; `prune` removes ones older than STATS_KEEP_DAYS.
"""

from __future__ import annotations

import hashlib
import logging
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from .db import UsageRow, session_scope, utcnow

log = logging.getLogger("concept_desk.stats")
STATS_KEEP_DAYS = 400


def _day(offset: int = 0) -> str:
    return (utcnow().date() - timedelta(days=offset)).isoformat()


def _bump(db, key: str, n: int = 1) -> None:
    from .limits import _add  # one atomic increment, shared with the limits

    _add(db, key, n)


def count(name: str, n: int = 1) -> None:
    """Add to today's counter. Never raises: statistics must not break a request."""
    if n <= 0:
        return
    db = session_scope()
    try:
        _bump(db, f"stat|{_day()}|{name}", n)
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        log.warning("stat not counted: %s", type(exc).__name__)
    finally:
        db.close()


def browser_started(desk: str) -> None:
    """A browser started research: counted once a day, and as returning if it first did so on an earlier day."""
    h = hashlib.sha256(f"stats|{desk}".encode()).hexdigest()[:20]
    today = _day()
    db = session_scope()
    try:
        first = db.scalar(select(UsageRow.count).where(UsageRow.key == f"stat|first|{h}"))
        if first is None:
            try:
                with db.begin_nested():
                    db.add(UsageRow(key=f"stat|first|{h}", count=int(today.replace("-", ""))))
            except IntegrityError:
                pass
        seen_today = f"stat|{today}|seen|{h}"
        if db.scalar(select(UsageRow.count).where(UsageRow.key == seen_today)) is None:
            db.add(UsageRow(key=seen_today, count=1))
            _bump(db, f"stat|{today}|browsers")
            if first is not None and first < int(today.replace("-", "")):
                _bump(db, f"stat|{today}|returning_browsers")
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        log.warning("browser not counted: %s", type(exc).__name__)
    finally:
        db.close()


def summary(days: int = 30) -> dict:
    """Totals over the last `days` days, and per day."""
    days = max(1, min(days, STATS_KEEP_DAYS))
    since = _day(days - 1)
    db = session_scope()
    try:
        rows = db.execute(select(UsageRow.key, UsageRow.count).where(UsageRow.key >= f"stat|{since}", UsageRow.key < "stat|first")).all()
        first = db.execute(select(UsageRow.count).where(UsageRow.key.like("stat|first|%"))).scalars().all()
    finally:
        db.close()
    per_day: dict[str, dict[str, int]] = {}
    totals: dict[str, int] = {}
    for key, n in rows:
        _, day, *rest = key.split("|")
        if rest and rest[0] == "seen":
            continue
        name = "|".join(rest)
        per_day.setdefault(day, {})[name] = per_day.get(day, {}).get(name, 0) + n
        totals[name] = totals.get(name, 0) + n
    done = totals.get("reports_completed", 0)
    avg = round(totals.get("report_ms_total", 0) / done / 1000, 1) if done else None
    tokens = {k.split(":", 1)[1]: v for k, v in totals.items() if k.startswith("tokens:")}
    floor = int(since.replace("-", ""))
    return {
        "days": days,
        "browser_days_started_research": totals.get("browsers", 0),  # unique per day, summed over the days
        "new_browsers": sum(1 for f in first if f >= floor),
        "returning_browser_days": totals.get("returning_browsers", 0),
        "reports_started": totals.get("reports_started", 0),
        "reports_completed": done,
        "reports_failed": totals.get("reports_failed", 0),
        "average_report_seconds": avg,
        "pdf_uploads": totals.get("pdf_uploads", 0),
        "pdf_ai_drafts": totals.get("pdf_ai_drafts", 0),
        "pdf_exports": totals.get("pdf_exports", 0),
        "llm_tokens_by_provider": tokens,
        "rejected_capacity": totals.get("rejected_capacity", 0),
        "rejected_quota": totals.get("rejected_quota", 0),
        "per_day": dict(sorted(per_day.items())),
    }


def prune() -> int:
    db = session_scope()
    try:
        old = _day(STATS_KEEP_DAYS)
        n = db.execute(delete(UsageRow).where(UsageRow.key >= "stat|0", UsageRow.key < f"stat|{old}")).rowcount
        db.commit()
        return n or 0
    finally:
        db.close()
