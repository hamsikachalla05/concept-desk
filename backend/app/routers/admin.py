"""GET /api/admin/stats: aggregate beta statistics for the owner, read with curl, never from a browser.

- Exists only when ADMIN_TOKEN is set (at least 24 characters); otherwise every request gets 404.
- The token goes in the X-Admin-Token header and is compared in constant time. A wrong or missing token also
  gets 404, so the endpoint does not reveal that it exists.
- Requests made by a web page (they carry Origin or Sec-Fetch-Site) are refused, so no site, ours included,
  can read the statistics through a visitor's browser.
- Only counts are returned: no idea, report, address or cookie.
"""

from __future__ import annotations

import hmac

from fastapi import APIRouter, Header, HTTPException, Query, Request, Response

from .. import limits, stats
from ..config import get_settings
from ..db import session_scope

router = APIRouter(prefix="/api/admin", include_in_schema=False)
MIN_TOKEN = 24


def _allowed(request: Request, token: str | None) -> bool:
    secret = get_settings().admin_token or ""
    if len(secret) < MIN_TOKEN or not token:
        return False
    if request.headers.get("origin") is not None or request.headers.get("sec-fetch-site") is not None:
        return False
    return hmac.compare_digest(token.encode(), secret.encode())


@router.get("/stats")
def admin_stats(request: Request, response: Response, days: int = Query(30, ge=1, le=400),
                x_admin_token: str | None = Header(None)) -> dict:
    if not _allowed(request, x_admin_token):
        raise HTTPException(404, "Not Found")
    response.headers["Cache-Control"] = "no-store"
    s = get_settings()
    out = stats.summary(days)
    db = session_scope()
    try:
        out["budgets"] = {
            "report_tokens_today": limits._count(db, limits._key("tokens")),
            "report_tokens_per_day": s.limit_llm_tokens_per_day,
            "pdf_tokens_today": limits._count(db, limits._key("pdf-tokens")),
            "pdf_tokens_per_day": s.limit_pdf_tokens_per_day,
            "tokens_this_month": limits._count(db, limits._month_key()),
            "tokens_per_month": s.limit_llm_tokens_per_month,
            "reports_today": limits._count(db, limits._key("all")),
            "reports_per_day": s.limit_reports_total_per_day,
        }
    finally:
        db.close()
    from .analyses import _tasks
    out["now"] = {"reports_running": sum(1 for t in _tasks.values() if not t.done()), "max_concurrent_reports": s.max_concurrent_reports}
    return out
