"""Public-beta limits."""

import pytest

from app.config import get_settings
from app.db import Base, get_engine, reset_engine, session_scope
from app.limits import add_tokens, client_ip, take_report, tokens_left
from fastapi import HTTPException
from starlette.requests import Request


def req(ip="1.1.1.1", xff=None):
    return Request({"type": "http", "client": (ip, 1), "headers": [(b"x-forwarded-for", xff.encode())] if xff else []})


@pytest.fixture
def db(monkeypatch):
    for k, v in {"PUBLIC_LIMITS": "true", "LIMIT_REPORTS_PER_DESK_PER_DAY": "2", "LIMIT_REPORTS_PER_IP_PER_DAY": "4",
                 "LIMIT_REPORTS_TOTAL_PER_DAY": "6", "LIMIT_LLM_TOKENS_PER_DAY": "100"}.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    reset_engine()
    engine = get_engine()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    s = session_scope()
    yield s
    s.close()


def take(db, desk, ip="1.1.1.1"):
    take_report(db, desk, req(ip))
    db.commit()


def test_one_browser(db):
    take(db, "a"); take(db, "a")
    with pytest.raises(HTTPException) as e:
        take(db, "a")
    assert e.value.status_code == 429 and "Try again in" in e.value.detail and int(e.value.headers["Retry-After"]) > 0
    take(db, "b")  # someone else on the same network is unaffected


def test_changing_the_browser_id_does_not_beat_the_network_limit(db):
    for i in range(4):
        take(db, f"desk{i}")
    with pytest.raises(HTTPException, match="network"):
        take(db, "desk9")
    take(db, "desk9", ip="2.2.2.2")


def test_everyone_together(db):
    for i in range(6):
        take(db, f"desk{i}", ip=f"3.3.3.{i}")
    with pytest.raises(HTTPException, match="limit of reports"):
        take(db, "new", ip="4.4.4.4")


def test_shared_beta_allowance(db, monkeypatch):
    from app.routers.analyses import _hourly
    s = get_settings()
    monkeypatch.setattr(s, "behind_vercel_forward", True)
    monkeypatch.setattr(s, "rate_limit_analyses_per_hour", 0)
    monkeypatch.setattr(s, "limit_reports_per_desk_per_day", 0)
    monkeypatch.setattr(s, "limit_reports_total_per_day", 20)
    for i in range(20):
        desk = "same" if i < 19 else "other"
        _hourly(desk, req())
        take(db, desk)
    with pytest.raises(HTTPException, match="limit of reports") as error:
        take(db, "fresh")
    assert error.value.status_code == 429
    add_tokens(100)
    assert not tokens_left()


def test_a_refused_request_costs_nothing(db):
    take(db, "a"); take(db, "a")
    for _ in range(5):
        with pytest.raises(HTTPException):
            take(db, "a")
    take(db, "b"); take(db, "c")  # still two places left for this network


def test_counts_survive_a_restart(db):
    take(db, "a"); take(db, "a")
    db.close()
    reset_engine()
    fresh = session_scope()
    with pytest.raises(HTTPException):
        take_report(fresh, "a", req())
    fresh.close()


def test_addresses_are_not_stored_in_clear(db):
    take(db, "my-desk", ip="9.8.7.6")
    from app.db import UsageRow
    assert not any("9.8.7.6" in r.key or "my-desk" in r.key for r in db.query(UsageRow))


def test_token_cap(db):
    assert tokens_left()
    add_tokens(100)
    assert not tokens_left()


def test_off_by_default_outside_production(monkeypatch):
    get_settings.cache_clear()
    assert get_settings().limits_on is False


def test_forged_forwarded_address_is_ignored(monkeypatch):
    assert client_ip(req("1.1.1.1", "6.6.6.6")) == "1.1.1.1"
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "1")
    get_settings.cache_clear()
    assert client_ip(req("10.0.0.1", "6.6.6.6, 5.5.5.5")) == "5.5.5.5"  # our proxy added the last one
