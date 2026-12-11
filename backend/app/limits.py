"""Daily limits for a public beta, counted in the database so a restart does not reset them.

Three limits on reports (one browser, one internet address, everyone together) and one on
language-model tokens. The address limit is generous because a whole college or office can
share one address, and it is skipped when the website forwards /api to us, because every
request then comes from the forwarder. Addresses are stored only as a hash that changes every day.
"""

from __future__ import annotations

import hashlib
import ipaddress
import logging
from datetime import datetime, time, timedelta, timezone

from fastapi import HTTPException, Request, status
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import get_settings
from .db import Analysis, UsageRow, session_scope, utcnow


def _today() -> str:
    return utcnow().date().isoformat()


def _seconds_to_midnight() -> int:
    now = utcnow()
    return int((datetime.combine(now.date() + timedelta(days=1), time(), timezone.utc) - now).total_seconds()) + 1


log = logging.getLogger("concept_desk.limits")


def _address(text: str) -> str | None:
    """A tidy IP address, or None. IPv6 is cut to its /64, because one home or phone owns that whole range."""
    text = text.strip().strip('"')
    if text.startswith("["):
        text = text[1:].split("]")[0]
    elif text.count(":") == 1:  # IPv4 with a port
        text = text.split(":")[0]
    try:
        ip = ipaddress.ip_address(text.split("%")[0])
    except ValueError:
        return None
    if ip.version == 6:
        if ip.ipv4_mapped:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network(f"{ip}/64", strict=False))
    return str(ip)


def forwarded_chain(request: Request) -> list[str]:
    return [p.strip() for h in request.headers.getlist("x-forwarded-for") for p in h.split(",") if p.strip()]


def client_ip(request: Request) -> str:
    """The visitor's address. Anyone can send a forwarded address, so only the entry that our
    own proxies added counts: the TRUSTED_PROXY_HOPS-th from the end. With 0 the header is
    ignored. If the header is shorter than that or unreadable, the connection's own address
    is used, so a mistake makes limits stricter rather than looser."""
    hops = get_settings().trusted_proxy_hops
    if hops > 0:
        chain = forwarded_chain(request)
        if len(chain) >= hops and (ip := _address(chain[-hops])):
            return ip
    host = request.client.host if request.client else ""
    return _address(host) or host or "unknown"


def _key(scope: str, value: str = "") -> str:
    day = _today()
    return f"{day}|{scope}|{hashlib.sha256(f'{day}|{value}'.encode()).hexdigest()[:24]}"


def _count(db: Session, key: str) -> int:
    return db.scalar(select(UsageRow.count).where(UsageRow.key == key)) or 0


def _add(db: Session, key: str, n: int, limit: int | None = None) -> bool:
    """Add in one statement, so two requests at once cannot both take the last place."""
    try:
        with db.begin_nested():
            db.add(UsageRow(key=key, count=0))
    except IntegrityError:
        pass
    stmt = update(UsageRow).where(UsageRow.key == key)
    if limit is not None:
        stmt = stmt.where(UsageRow.count + n <= limit)
    return db.execute(stmt.values(count=UsageRow.count + n).execution_options(synchronize_session=False)).rowcount == 1


def _refuse(message: str, retry: int) -> None:
    hours = retry // 3600
    when = f"in about {hours + 1} hours" if hours else f"in {retry // 60 + 1} minutes"
    raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, f"{message} Try again {when}.", headers={"Retry-After": str(retry)})


def take_report(db: Session, desk: str, request: Request) -> None:
    """Count one report, or raise a 429 that says why and when to come back."""
    s = get_settings()
    if not s.limits_on:
        return
    # How many, never which: this is how to find the right TRUSTED_PROXY_HOPS (docs/DEPLOYMENT.md).
    log.info("report requested: forwarded-for entries=%d trusted_proxy_hops=%d", len(forwarded_chain(request)), s.trusted_proxy_hops)
    db.execute(delete(UsageRow).where(UsageRow.key < (utcnow().date() - timedelta(days=2)).isoformat()))
    retry = _seconds_to_midnight()
    checks = [(s.limit_reports_per_desk_per_day, _key("desk", desk), "You have used today's reports.")]
    if s.network_limits_on:
        checks.append((s.limit_reports_per_ip_per_day, _key("ip", client_ip(request)), "Too many reports have been started from your network today."))
    checks.append((s.limit_reports_total_per_day, _key("all"), "Concept Desk has reached its limit of reports for today."))
    for limit, key, message in checks:
        if limit > 0 and not _add(db, key, 1, limit):
            db.rollback()  # gives back the places already taken
            _refuse(message, retry)
    # After counting, not before: the count locks this browser's row until we commit, so two
    # requests at the same instant cannot both find nothing running.
    if db.scalar(select(Analysis.id).where(Analysis.desk_id == desk, Analysis.status.in_(["queued", "running"])).limit(1)):
        db.rollback()
        _refuse("You already have a report in progress. Wait for it to finish.", 60)


def tokens_left() -> bool:
    cap = get_settings().limit_llm_tokens_per_day
    if cap <= 0:
        return True
    db = session_scope()
    try:
        return _count(db, _key("tokens")) < cap
    finally:
        db.close()


def add_tokens(n: int) -> None:
    if n <= 0:
        return
    db = session_scope()
    try:
        _add(db, _key("tokens"), n)
        db.commit()
    finally:
        db.close()
