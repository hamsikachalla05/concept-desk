"""Anonymous cookie sessions, request-forgery checks, security headers, deleting and keeping data."""

import asyncio
import time
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app import cache
from app.config import get_settings
from app.db import Analysis, Idea, LLMCacheRow, SearchCacheRow, init_db, reset_engine, session_scope, utcnow
from app.llm.client import LLMClient
from app.research.pipeline import ResearchPipeline
from app.session import desk_of

from .factories import adapters, desk_cookie
from .test_api import IDEA, client, wait_done  # noqa: F401

SITE = "http://localhost:5173"


def cookie_of(r) -> str | None:
    return r.cookies.get("cd_session")


# ------------------------------------------------------------------ the cookie


def test_a_new_browser_gets_an_httponly_cookie_and_keeps_its_desk(monkeypatch):
    reset_engine()
    init_db()
    from app import main
    from app.routers import analyses
    monkeypatch.setattr(analyses, "pipeline_factory",
                        lambda progress=None: ResearchPipeline(adapters=adapters(), llm=LLMClient(), verify_urls=False, progress=progress))
    with TestClient(main.app) as c:  # keeps cookies like a browser
        r = c.post("/api/session", headers={"Origin": SITE})
        assert r.status_code == 200 and r.json()["retention_days"] == 180
        raw = r.headers["set-cookie"].lower()
        assert "httponly" in raw and "samesite=lax" in raw and "max-age=15552000" in raw and "path=/" in raw
        token = cookie_of(r)
        aid = c.post("/api/analyses", json=IDEA, headers={"Origin": SITE}).json()["id"]
        assert wait_done(c, aid, headers={})["status"] == "completed"
        assert [x["id"] for x in c.get("/api/analyses").json()] == [aid]
        assert cookie_of(c.get("/api/analyses")) == token  # the same desk, kept alive
        db = session_scope()
        assert db.get(Analysis, aid).desk_id == desk_of(token) != token  # only a hash is stored
        db.close()
    c2 = TestClient(main.app)
    assert c2.get("/api/analyses").json() == []  # a different browser sees nothing


def test_health_and_demo_set_no_cookie(client):  # noqa: F811
    for path in ("/api/health", "/api/demo/report"):
        assert "set-cookie" not in client.get(path).headers


def test_production_cookie_is_secure_and_host_only(monkeypatch):
    from starlette.requests import Request
    from starlette.responses import Response

    from app.session import apply_cookie, desk_session
    monkeypatch.setenv("APP_ENV", "production")
    get_settings.cache_clear()
    req = Request({"type": "http", "headers": []})
    desk_session(req)
    resp = Response()
    apply_cookie(req, resp)
    raw = resp.headers["set-cookie"]
    assert raw.startswith("__Host-cd_session=") and "Secure" in raw and "HttpOnly" in raw and "Domain" not in raw


# ------------------------------------------------------------------ moving an old desk (development only)


def _old_desk_with_one_analysis(old: str) -> str:
    db = session_scope()
    idea = Idea(desk_id=old, title="Old idea", description="An idea saved by an older version of the site.")
    db.add(idea)
    db.flush()
    a = Analysis(idea_id=idea.id, desk_id=old, status="completed", progress=[])
    db.add(a)
    db.commit()
    db.close()
    return a.id


def test_an_old_desk_id_moves_to_the_cookie_once(client):  # noqa: F811
    old = "3f2b8c1e-9a4d-4e7b-8c61-5d0a92f7b314"
    aid = _old_desk_with_one_analysis(old)
    me = desk_cookie()
    r = client.post("/api/session", headers={**me, "X-Desk-Id": old})
    assert r.json()["migrated"] == 1
    assert [x["id"] for x in client.get("/api/analyses", headers=me).json()] == [aid]
    assert client.post("/api/session", headers={**desk_cookie(), "X-Desk-Id": old}).json()["migrated"] == 0


def test_moving_old_desks_is_off_in_production(client, monkeypatch):  # noqa: F811
    import secrets
    password = secrets.token_urlsafe(24)
    monkeypatch.setenv("BETA_PASSWORD", password)
    client.auth = ("beta", password)
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "false")  # the test client talks plain HTTP
    monkeypatch.setenv("PUBLIC_LIMITS", "false")
    get_settings.cache_clear()
    old = "a81d6f03-27ce-4b95-9e40-c3f76b1d8e52"
    _old_desk_with_one_analysis(old)
    me = {"Cookie": "cd_session=" + "q" * 43}
    assert client.post("/api/session", headers={**me, "X-Desk-Id": old}).json()["migrated"] == 0
    assert client.get("/api/analyses", headers=me).json() == []


# ------------------------------------------------------------------ cross-site requests


@pytest.mark.parametrize("headers,code", [
    ({"Origin": SITE}, 200),
    ({"Origin": "https://evil.example"}, 403),
    ({"Origin": "null"}, 403),
    ({"Referer": f"{SITE}/desk"}, 200),
    ({"Referer": "https://evil.example/page"}, 403),
    ({"Sec-Fetch-Site": "cross-site"}, 403),
    ({"Sec-Fetch-Site": "same-origin"}, 200),
    ({}, 200),  # not a browser: it has no visitor's cookie to misuse
])
def test_changes_from_other_sites_are_refused(client, headers, code):  # noqa: F811
    r = client.delete("/api/desk", headers={**desk_cookie(), **headers})
    assert r.status_code == code
    if code == 403:
        assert "set-cookie" not in r.headers


def test_reading_is_not_blocked_by_origin(client):  # noqa: F811
    assert client.get("/api/analyses", headers={**desk_cookie(), "Origin": "https://evil.example"}).status_code == 200


def test_credentials_are_allowed_only_for_our_site(client):  # noqa: F811
    ok = client.options("/api/analyses", headers={"Origin": SITE, "Access-Control-Request-Method": "POST"})
    assert ok.headers.get("access-control-allow-origin") == SITE and ok.headers.get("access-control-allow-credentials") == "true"
    bad = client.options("/api/analyses", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert bad.headers.get("access-control-allow-origin") is None


def test_api_answers_carry_a_strict_content_security_policy(client):  # noqa: F811
    for r in (client.get("/api/health"), client.get("/api/analyses", headers=desk_cookie())):
        assert r.headers["Content-Security-Policy"].startswith("default-src 'none'")
        assert r.headers["X-Frame-Options"] == "DENY"


# ------------------------------------------------------------------ deleting


def test_delete_everything_removes_ideas_reports_and_saved_answers_and_ends_the_session(client):  # noqa: F811
    me, other = desk_cookie(), desk_cookie()
    aid = client.post("/api/analyses", json=IDEA, headers=me).json()["id"]
    wait_done(client, aid, headers=me)
    keep = client.post("/api/analyses", json=IDEA, headers=other).json()["id"]
    wait_done(client, keep, headers=other)
    tag = cache.idea_fingerprint(type("I", (), IDEA)())
    db = session_scope()
    db.add(LLMCacheRow(key="z" * 64, provider="p", model="m", task="t", tag=tag, payload={}, expires_at=utcnow() + timedelta(days=1)))
    db.commit()
    db.close()
    r = client.delete("/api/desk", headers=me)
    assert r.status_code == 200 and r.json() == {"ideas": 1, "analyses": 1}
    assert 'cd_session=""' in r.headers["set-cookie"] and "max-age=0" in r.headers["set-cookie"].lower()
    assert client.get("/api/analyses", headers=me).json() == []
    assert client.get(f"/api/analyses/{aid}", headers=me).status_code == 404
    assert [x["id"] for x in client.get("/api/analyses", headers=other).json()] == [keep]  # other desks untouched
    db = session_scope()
    assert db.get(LLMCacheRow, "z" * 64) is None
    db.close()


def test_deleting_a_running_analysis_stops_it_and_forgets_what_it_saved(monkeypatch):
    reset_engine()
    init_db()
    from app import main
    from app.routers import analyses
    monkeypatch.setenv("CACHE_ENABLED", "true")
    get_settings.cache_clear()
    started, tag = [], cache.idea_fingerprint(type("I", (), IDEA)())

    class Slow(ResearchPipeline):
        async def run(self, idea):
            cache.put_llm_result("r" * 64, {"x": 1}, provider="p", model="m", task="t", tag=tag)
            started.append(1)
            await asyncio.sleep(30)

    monkeypatch.setattr(analyses, "pipeline_factory", lambda progress=None: Slow(adapters=[], llm=LLMClient(), progress=progress))
    me = desk_cookie()
    with TestClient(main.app) as c:
        aid = c.post("/api/analyses", json=IDEA, headers=me).json()["id"]
        for _ in range(100):
            if started:
                break
            time.sleep(0.02)
        assert started and aid in analyses._tasks
        assert c.delete(f"/api/analyses/{aid}", headers=me).status_code == 204
        for _ in range(100):
            if aid not in analyses._tasks:
                break
            time.sleep(0.02)
        assert aid not in analyses._tasks
    assert cache.get_llm_result("r" * 64) is None


# ------------------------------------------------------------------ keeping data for a limited time


def test_old_ideas_and_reports_are_deleted_after_the_retention_period(client):  # noqa: F811
    from app.routers.analyses import delete_expired
    me = desk_cookie()
    old_id = client.post("/api/analyses", json=IDEA, headers=me).json()["id"]
    wait_done(client, old_id, headers=me)
    new_id = client.post("/api/analyses", json={**IDEA, "title": "A newer idea"}, headers=me).json()["id"]
    wait_done(client, new_id, headers=me)
    db = session_scope()
    a = db.get(Analysis, old_id)
    a.created_at = a.idea.created_at = utcnow() - timedelta(days=181)
    db.commit()
    db.close()
    assert delete_expired() == 2  # the analysis and its idea
    assert [x["id"] for x in client.get("/api/analyses", headers=me).json()] == [new_id]


def test_retention_zero_keeps_everything(monkeypatch):
    from app.routers.analyses import delete_expired
    monkeypatch.setenv("DATA_RETENTION_DAYS", "0")
    get_settings.cache_clear()
    assert delete_expired() == 0


def test_expired_saved_searches_are_cleaned_up(client):  # noqa: F811
    from app.main import clean_up
    db = session_scope()
    db.add(SearchCacheRow(key="e" * 64, provider="p", payload=[], retrieved_at=utcnow(), expires_at=utcnow() - timedelta(hours=1)))
    db.add(SearchCacheRow(key="f" * 64, provider="p", payload=[], retrieved_at=utcnow(), expires_at=utcnow() + timedelta(hours=1)))
    db.commit()
    db.close()
    clean_up()
    db = session_scope()
    assert db.get(SearchCacheRow, "e" * 64) is None and db.get(SearchCacheRow, "f" * 64) is not None
    db.close()


# ------------------------------------------------------------------ behind the website's /api forward


def test_behind_the_forward_network_limits_are_off_but_browser_and_total_limits_stay(monkeypatch, tmp_path):
    from starlette.requests import Request

    from fastapi import HTTPException

    from app import limits
    from app.db import Base, get_engine
    for k, v in {"PUBLIC_LIMITS": "true", "BEHIND_VERCEL_FORWARD": "true", "LIMIT_REPORTS_PER_DESK_PER_DAY": "3",
                 "LIMIT_REPORTS_PER_IP_PER_DAY": "2", "LIMIT_REPORTS_TOTAL_PER_DAY": "5",
                 "DATABASE_URL": f"sqlite:///{tmp_path.as_posix()}/f.db"}.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    reset_engine()
    Base.metadata.create_all(get_engine())
    forwarder = Request({"type": "http", "client": ("76.76.21.1", 1), "headers": []})
    db = session_scope()
    try:
        for i in range(3):
            limits.take_report(db, "one", forwarder)
            db.commit()
        with pytest.raises(HTTPException, match="today's reports"):
            limits.take_report(db, "one", forwarder)
        for d in ("two", "three"):  # more than the per-network 2 from one address
            limits.take_report(db, d, forwarder)
            db.commit()
        with pytest.raises(HTTPException, match="limit of reports for today"):
            limits.take_report(db, "four", forwarder)
    finally:
        db.close()
        reset_engine()


def test_behind_the_forward_the_hourly_network_limit_is_off(client, monkeypatch):  # noqa: F811
    from app.ratelimit import RateLimiter
    from app.routers import analyses
    monkeypatch.setenv("BEHIND_VERCEL_FORWARD", "true")
    get_settings.cache_clear()
    monkeypatch.setattr(analyses, "_ip_limiter", RateLimiter(1, 3600))
    monkeypatch.setattr(analyses, "_limiter", RateLimiter(1, 3600))
    me = desk_cookie()
    assert [client.post("/api/analyses", json=IDEA, headers=desk_cookie()).status_code for _ in range(3)] == [202] * 3
    assert [client.post("/api/analyses", json={**IDEA, "title": f"Idea {i}"}, headers=me).status_code for i in range(2)] == [202, 429]
