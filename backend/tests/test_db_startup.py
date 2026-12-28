"""Startup waits out a short database outage, and still fails when the database stays away."""

from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import OperationalError, ProgrammingError

from app import db


class FakeEngine:
    """Raises the given errors in turn, then connects. `repeat` raises the first one for ever."""

    def __init__(self, *errors, repeat=False, dialect="postgresql"):
        self.dialect = SimpleNamespace(name=dialect)
        self.errors = list(errors)
        self.repeat = repeat
        self.attempts = 0

    def connect(self):
        self.attempts += 1
        if self.repeat:
            raise self.errors[0]
        if self.errors:
            raise self.errors.pop(0)
        return nullcontext()


@pytest.fixture
def clock(monkeypatch):
    """A clock that only moves when the code sleeps."""
    state = SimpleNamespace(now=0.0, sleeps=[])

    def sleep(seconds):
        state.sleeps.append(seconds)
        state.now += seconds

    monkeypatch.setattr(db, "time", SimpleNamespace(monotonic=lambda: state.now, sleep=sleep))
    return state


def unreachable():
    return OperationalError("connect", None, Exception("tenant/user not found"))


def test_connects_first_time_without_waiting(clock):
    engine = FakeEngine()
    db._wait_for_database(engine)
    assert engine.attempts == 1
    assert clock.sleeps == []


def test_recovers_from_a_short_outage(clock):
    engine = FakeEngine(unreachable(), unreachable(), unreachable())
    db._wait_for_database(engine)
    assert engine.attempts == 4
    assert clock.sleeps == [1, 2, 4]


def test_gives_up_with_the_original_error(clock):
    err = unreachable()
    engine = FakeEngine(err, repeat=True)
    with pytest.raises(OperationalError) as caught:
        db._wait_for_database(engine)
    assert caught.value is err
    assert engine.attempts > 5
    assert max(clock.sleeps) == db.CONNECT_RETRY_MAX_DELAY
    assert clock.now <= db.CONNECT_RETRY_SECONDS


def test_other_errors_are_not_retried(clock):
    engine = FakeEngine(ProgrammingError("connect", None, Exception("bad")))
    with pytest.raises(ProgrammingError):
        db._wait_for_database(engine)
    assert engine.attempts == 1
    assert clock.sleeps == []


def test_sqlite_is_not_probed(clock):
    engine = FakeEngine(unreachable(), dialect="sqlite")
    db._wait_for_database(engine)
    assert engine.attempts == 0


def test_init_db_waits_before_creating_tables(monkeypatch):
    calls = []
    engine = object()
    monkeypatch.setattr(db, "get_engine", lambda: engine)
    monkeypatch.setattr(db, "_wait_for_database", lambda e: calls.append("wait"))
    monkeypatch.setattr(db.Base.metadata, "create_all", lambda e: calls.append("create"))
    monkeypatch.setattr(db, "_add_missing_columns", lambda e: calls.append("columns"))
    db.init_db()
    assert calls == ["wait", "create", "columns"]
