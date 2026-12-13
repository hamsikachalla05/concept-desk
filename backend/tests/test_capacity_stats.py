"""Beta: bounded concurrency, monthly budget, free models only, aggregate statistics behind a token."""

from __future__ import annotations

import asyncio

from fastapi.testclient import TestClient

from app.config import get_settings
from tests.test_api import DESK, IDEA, client, wait_done  # noqa: F401  (fixture)

TOKEN = "t" * 32


def _admin(c, token=TOKEN, **headers):
    return c.get("/api/admin/stats", headers={"X-Admin-Token": token, **headers} if token else headers)


def test_admin_stats_needs_the_token_and_is_closed_to_web_pages(client, monkeypatch):
    assert _admin(client).status_code == 404  # no ADMIN_TOKEN: the endpoint does not exist
    monkeypatch.setenv("ADMIN_TOKEN", "short")
    get_settings.cache_clear()
    assert _admin(client, "short").status_code == 404  # too short to be safe: still off
    monkeypatch.setenv("ADMIN_TOKEN", TOKEN)
    get_settings.cache_clear()
    assert _admin(client, "x" * 32).status_code == 404
    assert _admin(client, None).status_code == 404
    assert _admin(client, Origin="http://localhost:5173").status_code == 404
    assert _admin(client, **{"Sec-Fetch-Site": "same-origin"}).status_code == 404
    r = _admin(client)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    assert r.json()["budgets"]["tokens_per_month"] > 0


def test_stats_count_reports_browsers_and_exports_without_any_idea_text(client, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", TOKEN)
    get_settings.cache_clear()
    from tests.factories import desk_cookie
    me = desk_cookie()  # a browser never seen before
    before = _admin(client).json()
    aid = client.post("/api/analyses", json={**IDEA, "title": "Stats counting idea"}, headers=me).json()["id"]
    assert wait_done(client, aid, me)["status"] == "completed"
    assert client.get(f"/api/analyses/{aid}/pdf", headers=me).status_code == 200
    body = _admin(client).text
    out = _admin(client).json()
    d = lambda k: out[k] - before[k]  # noqa: E731  (the test database is shared by the whole run)
    assert d("reports_started") == 1 and d("reports_completed") == 1 and d("reports_failed") == 0
    assert d("browser_days_started_research") == 1 and d("new_browsers") == 1 and d("returning_browser_days") == 0
    assert d("pdf_exports") == 1 and out["average_report_seconds"] is not None
    for private in ("Stats counting idea", IDEA["description"][:30], aid):
        assert private not in body
    from app.db import UsageRow, session_scope
    db = session_scope()
    keys = [k for (k,) in db.query(UsageRow.key).all()]
    db.close()
    assert not [k for k in keys if IDEA["title"].split()[0].lower() in k.lower()]


def test_a_busy_server_refuses_new_research_without_using_the_allowance(client, monkeypatch):
    from app.routers import analyses

    monkeypatch.setenv("MAX_CONCURRENT_REPORTS", "1")
    monkeypatch.setenv("ADMIN_TOKEN", TOKEN)
    get_settings.cache_clear()

    class Pending:
        def done(self):
            return False

    monkeypatch.setitem(analyses._tasks, "other", Pending())
    before = _admin(client).json()
    r = client.post("/api/analyses", json=IDEA, headers=DESK)
    assert r.status_code == 503 and r.headers["retry-after"] == "60"
    assert "saved reports are still available" in r.json()["detail"]
    assert client.get("/api/analyses", headers=DESK).status_code == 200  # browsing still works
    out = _admin(client).json()
    assert out["rejected_capacity"] - before["rejected_capacity"] == 1
    assert out["reports_started"] == before["reports_started"]
    assert out["budgets"]["reports_today"] == before["budgets"]["reports_today"]


def test_the_monthly_budget_stops_language_model_use(monkeypatch):
    from app import limits

    monkeypatch.setenv("LIMIT_LLM_TOKENS_PER_MONTH", "1000")
    monkeypatch.setenv("LIMIT_LLM_TOKENS_PER_DAY", "0")
    get_settings.cache_clear()
    from app.db import init_db, reset_engine
    reset_engine()
    init_db()
    assert limits.tokens_left() and limits.reserve_pdf_tokens(10)
    limits.add_tokens(600)
    limits.settle_pdf_tokens(10, 500)  # a PDF draft's real use counts towards the month too
    assert not limits.month_tokens_left()
    assert not limits.tokens_left() and not limits.reserve_pdf_tokens(10)


def test_paid_openrouter_models_are_never_used(monkeypatch):
    from app.llm.providers import configured_providers

    monkeypatch.setenv("LLM_PROVIDER_ORDER", "openrouter")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key-not-real")
    monkeypatch.setenv("OPENROUTER_MODEL_STRONG", "some/paid-model")
    get_settings.cache_clear()
    assert configured_providers() == []
    monkeypatch.setenv("OPENROUTER_MODEL_STRONG", "some/model:free")
    get_settings.cache_clear()
    assert [p.name for p in configured_providers()] == ["openrouter"]


def test_a_browser_coming_back_on_a_later_day_counts_as_returning(client):
    import hashlib

    from app import stats
    from app.db import UsageRow, session_scope

    desk = "returning-desk-for-test"
    h = hashlib.sha256(f"stats|{desk}".encode()).hexdigest()[:20]
    db = session_scope()
    db.add(UsageRow(key=f"stat|first|{h}", count=20260101))
    db.commit()
    db.close()
    before = stats.summary(1)["returning_browser_days"]
    stats.browser_started(desk)
    stats.browser_started(desk)  # twice on one day counts once
    assert stats.summary(1)["returning_browser_days"] == before + 1
