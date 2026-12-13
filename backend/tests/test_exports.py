"""PDF exports: rendered once per unchanged report, a few at a time, never with an AI call."""

from __future__ import annotations

import threading
import time

from app.config import get_settings
from app.report.exports import Busy, ExportCache
from tests.test_api import client  # noqa: F401  (fixture)


def test_an_unchanged_report_is_rendered_once():
    c = ExportCache()
    calls = []
    render = lambda: calls.append(1) or b"%PDF-1"  # noqa: E731
    assert c.get("a", "v1", render) == b"%PDF-1"
    assert c.get("a", "v1", render) == b"%PDF-1"
    assert len(calls) == 1 and c.hits == 1
    c.get("a", "v2", render)  # a new version is rendered again
    assert len(calls) == 2
    c.forget("a")
    c.get("a", "v2", render)
    assert len(calls) == 3


def test_simultaneous_downloads_of_one_report_share_one_render():
    c = ExportCache()
    calls = []

    def render():
        calls.append(1)
        time.sleep(0.2)
        return b"%PDF"

    out = []
    ts = [threading.Thread(target=lambda: out.append(c.get("a", "v", render))) for _ in range(5)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert out == [b"%PDF"] * 5 and len(calls) == 1


def test_renders_are_bounded_and_a_long_wait_is_refused(monkeypatch):
    monkeypatch.setenv("PDF_RENDER_SLOTS", "1")
    monkeypatch.setenv("PDF_RENDER_WAIT_SECONDS", "0.1")
    get_settings.cache_clear()
    c = ExportCache()
    running = []
    peak = []

    def render():
        running.append(1)
        peak.append(len(running))
        time.sleep(0.4)
        running.pop()
        return b"%PDF"

    errors = []

    def one(i):
        try:
            c.get(f"r{i}", "v", render)
        except Busy:
            errors.append(i)

    ts = [threading.Thread(target=one, args=(i,)) for i in range(3)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert max(peak) == 1
    assert len(errors) == 2  # the others were told to try again instead of piling up


def test_the_cache_stays_within_its_size(monkeypatch):
    monkeypatch.setenv("PDF_CACHE_MB", "1")
    get_settings.cache_clear()
    c = ExportCache()
    for i in range(5):
        c.get(str(i), "v", lambda: b"x" * 300_000)
    assert c._size <= 1024 * 1024 and "4" in {k[0] for k in c._items}


def test_export_endpoint_renders_once_and_forgets_on_delete(client):
    from app.report.exports import exports
    from tests.test_api import DESK, IDEA, wait_done

    aid = client.post("/api/analyses", json=IDEA, headers=DESK).json()["id"]
    assert wait_done(client, aid)["status"] == "completed"
    first = client.get(f"/api/analyses/{aid}/pdf", headers=DESK)
    again = client.get(f"/api/analyses/{aid}/pdf", headers=DESK)
    assert first.status_code == again.status_code == 200 and first.content == again.content
    assert exports.renders == 1 and exports.hits == 1
    from fastapi.testclient import TestClient

    from app.main import app
    from tests.factories import desk_cookie
    with TestClient(app) as other:  # another browser gets nothing, cached or not
        assert other.get(f"/api/analyses/{aid}/pdf", headers=desk_cookie()).status_code == 404
    assert client.delete(f"/api/analyses/{aid}", headers=DESK).status_code == 204
    assert not [k for k in exports._items if k[0] == aid]
