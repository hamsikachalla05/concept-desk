"""Integration tests through the HTTP API with fake research sources."""

import time

import pytest
from fastapi.testclient import TestClient

from app.db import init_db, reset_engine
from app.llm.client import LLMClient
from app.research.pipeline import ResearchPipeline

from .factories import adapters, desk_cookie

DESK = desk_cookie()
OTHER = desk_cookie()
IDEA = {
    "title": "Study Buddy Planner",
    "description": "An app that builds a personalised study schedule for university students from exam dates with reminders.",
    "category": "software",
}


@pytest.fixture
def client(monkeypatch):
    reset_engine()
    from app import main
    from app.routers import analyses

    init_db()
    analyses._limiter = None
    monkeypatch.setattr(analyses, "pipeline_factory",
                        lambda progress=None: ResearchPipeline(adapters=adapters(), llm=LLMClient(), verify_urls=False, progress=progress))
    with TestClient(main.app) as c:
        yield c


def wait_done(client, aid, headers=DESK):
    for _ in range(100):
        r = client.get(f"/api/analyses/{aid}", headers=headers).json()
        if r["status"] in ("completed", "failed"):
            return r
        time.sleep(0.05)
    raise AssertionError("analysis did not finish")


def test_health_lists_capabilities(client):
    r = client.get("/api/health").json()
    caps = {c["provider"]: c for c in r["capabilities"]}
    assert caps["gemini"]["available"] is False and "GEMINI_API_KEY" in caps["gemini"]["reason"]
    assert caps["tavily"]["available"] is False
    assert caps["github"]["available"] is True


def test_connection_setup_failure_is_private_and_actionable(client, monkeypatch, caplog):
    from app import http

    def denied():
        raise PermissionError(13, "private-setup-detail")

    monkeypatch.setattr(http, "ssl_context", denied)
    aid = client.post("/api/analyses", json=IDEA, headers=DESK).json()["id"]
    result = wait_done(client, aid)
    assert result["status"] == "failed" and result["stage"] == "initialise"
    assert "secure connection" in result["error"] and not result["report"]
    assert "kind=secure_connection_initialization" in caplog.text
    assert "errno=13" in caplog.text
    assert "private-setup-detail" not in caplog.text + result["error"]


def test_submit_poll_report_pdf_bookmark_flow(client):
    r = client.post("/api/analyses", json=IDEA, headers=DESK)
    assert r.status_code == 202
    aid = r.json()["id"]
    done = wait_done(client, aid)
    assert done["status"] == "completed", done.get("error")
    rep = done["report"]
    assert rep["mode"] == "evidence_only" and rep["sources"]
    assert [p["stage"] for p in done["progress"] if p["status"] == "done"][:2] == ["understand", "search"]

    lst = client.get("/api/analyses", headers=DESK).json()
    assert lst[0]["id"] == aid and lst[0]["headline"]
    assert client.get("/api/analyses?q=buddy", headers=DESK).json()
    assert client.get("/api/analyses?q=zzzz", headers=DESK).json() == []

    b = client.patch(f"/api/ideas/{done['idea_id']}/bookmark", json={"bookmarked": True}, headers=DESK)
    assert b.status_code == 200 and b.json()["bookmarked"] is True
    assert len(client.get("/api/analyses?bookmarked=true", headers=DESK).json()) == 1

    pdf = client.get(f"/api/analyses/{aid}/pdf", headers=DESK)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"

    rerun = client.post(f"/api/analyses/{aid}/rerun", headers=DESK)
    assert rerun.status_code == 202
    wait_done(client, rerun.json()["id"])

    assert client.delete(f"/api/analyses/{aid}", headers=DESK).status_code == 204
    assert client.get(f"/api/analyses/{aid}", headers=DESK).status_code == 404


def test_desks_are_isolated(client):
    aid = client.post("/api/analyses", json=IDEA, headers=DESK).json()["id"]
    wait_done(client, aid)
    assert client.get(f"/api/analyses/{aid}", headers=OTHER).status_code == 404
    assert client.get("/api/analyses", headers=OTHER).json() == []


def test_validation_errors(client):
    assert client.post("/api/analyses", json={"title": "x", "description": "short"}, headers=DESK).status_code == 422
    assert client.post("/api/analyses", json={**IDEA, "category": "spaceships"}, headers=DESK).status_code == 422
    assert client.post("/api/analyses", json={**IDEA, "description": " " * 30}, headers=DESK).status_code == 422


def test_rate_limit(client, monkeypatch):
    from app.ratelimit import RateLimiter
    from app.routers import analyses
    analyses._limiter = RateLimiter(2, 3600)
    # three different ideas: the same idea while it is still running is answered with that run, not counted again
    codes = [client.post("/api/analyses", json={**IDEA, "title": f"{IDEA['title']} {i}"}, headers=DESK).status_code for i in range(3)]
    assert codes == [202, 202, 429]


def test_failed_run_reports_error_without_report(client, monkeypatch):
    from app.routers import analyses

    class Boom(ResearchPipeline):
        async def run(self, idea):
            raise RuntimeError("kaboom")

    monkeypatch.setattr(analyses, "pipeline_factory", lambda progress=None: Boom(adapters=[], llm=LLMClient(), progress=progress))
    aid = client.post("/api/analyses", json=IDEA, headers=DESK).json()["id"]
    done = wait_done(client, aid)
    assert done["status"] == "failed" and done["report"] is None and "kaboom" not in done["error"]
    assert client.get(f"/api/analyses/{aid}/pdf", headers=DESK).status_code == 409


def test_demo_report_is_labelled(client):
    r = client.get("/api/demo/report").json()
    assert r["is_demo"] is True and r["mode"] == "demo"
    assert all(".example" in s["url"] or "example.com" in s["url"] or "10.5555" in s["url"] for s in r["sources"])
    pdf = client.get("/api/demo/report/pdf")
    assert pdf.content[:4] == b"%PDF"
