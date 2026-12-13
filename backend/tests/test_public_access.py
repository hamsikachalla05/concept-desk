from app.config import get_settings
from .test_api import client  # noqa: F401


def test_anonymous_production_access(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "cors_origins", "https://concept-desk.vercel.app")
    monkeypatch.setattr(settings, "admin_token", None)
    assert client.get("/healthz").status_code == 204
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/admin/stats").status_code == 404
    for origin, status in [("https://other.example", 403), ("https://concept-desk.vercel.app", 200)]:
        response = client.post("/api/session", headers={"Origin": origin})
        assert response.status_code == status
        assert "www-authenticate" not in response.headers
