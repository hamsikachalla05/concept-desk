import secrets

import pytest

from app.config import get_settings
from .test_api import client  # noqa: F401


def test_beta_gate(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "app_env", "production")
    for unavailable in (None, "", "short"):
        monkeypatch.setattr(settings, "beta_password", unavailable)
        assert client.get("/api/health").status_code == 503
        assert client.get("/healthz").status_code == 204
    password = secrets.token_urlsafe(32)
    monkeypatch.setattr(settings, "beta_password", password)
    for path in ("/", "/docs", "/openapi.json", "/api/health", "/api/analyses",
                 "/api/admin/stats", "/api/demo/report/pdf", "/api/analyses/fake/pdf"):
        denied = client.get(path)
        assert denied.status_code == 401 and "no-store" in denied.headers["cache-control"]
        assert "set-cookie" not in denied.headers
    assert client.post("/api/analyses", json={}).status_code == 401
    assert client.post("/api/session", auth=("beta", password + "!")).status_code == 401
    assert client.get("/api/health", auth=("other", password)).status_code == 401
    client.auth = ("beta", password)
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/admin/stats").status_code == 404
    assert client.post("/api/session", headers={"Origin": "https://other.example"}).status_code == 403
    assert client.post("/api/session").status_code == 200
    monkeypatch.setattr(settings, "beta_password", secrets.token_urlsafe(32))
    assert client.get("/api/analyses").status_code == 401
