"""Saved language model answers and search results, plus sharing of identical live requests.

Cache keys are SHA-256 hashes, so neither ideas nor queries appear in them. The saved
answers themselves can contain idea-derived text, so they expire and are removed when the
idea is deleted. A cache problem is never fatal: the caller just makes the live request.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import asdict
from datetime import timedelta, timezone
from typing import TYPE_CHECKING, Any
from weakref import WeakKeyDictionary

from pydantic import BaseModel
from sqlalchemy import delete

from .config import get_settings
from .db import LLMCacheRow, SearchCacheRow, session_scope, utcnow

if TYPE_CHECKING:
    import httpx

    from .research.adapters.base import Adapter, RawResult

log = logging.getLogger("concept_desk.cache")


def _digest(*parts: Any) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()


def normalise(text: str | None) -> str:
    return " ".join((text or "").lower().split())


def idea_fingerprint(idea: Any) -> str:
    """The same for two submissions that differ only in capitals or spacing."""
    fields = ("title", "description", "problem", "audience", "solution", "category", "tech_preferences")
    parts = [re.sub(r"\s+", " ", str(getattr(idea, f, None) or "")).strip().lower() for f in fields]
    notes = re.sub(r"\s+", " ", str(getattr(idea, "pdf_notes", None) or "")).strip().lower()
    if notes:  # only when there are notes, so ideas without them keep the fingerprint they always had
        parts.append(notes)
    return _digest("idea", *parts)


def llm_key(*, provider: str, model: str, prompt_version: str, schema: type[BaseModel], system: str, prompt: str, evidence: Any) -> str:
    return _digest("llm", provider, model, prompt_version, schema.__name__, _digest(schema.model_json_schema()),
                   _digest(normalise(system)), _digest(normalise(prompt)), _digest("evidence", evidence))


def search_key(adapter: Adapter, query: str, limit: int) -> str:
    return _digest("search", adapter.provider, adapter.cache_version, normalise(query), limit)


# ------------------------------------------------------------------ storage


def _quietly(what: str, fn: Callable[[Any], Any]) -> Any:
    """Run a small database operation; on failure log the kind of error only and carry on."""
    db = None
    try:
        db = session_scope()
        out = fn(db)
        db.commit()
        return out
    except Exception as exc:  # noqa: BLE001
        log.warning("cache %s failed: %s", what, type(exc).__name__)
        if db is not None:
            db.rollback()
        return None
    finally:
        if db is not None:
            db.close()


def get_llm_result(key: str) -> dict | None:
    if not get_settings().cache_enabled:
        return None

    def read(db):
        row = db.get(LLMCacheRow, key)
        return row.payload if row and row.expires_at.replace(tzinfo=timezone.utc) > utcnow() else None

    return _quietly("read", read)


def put_llm_result(key: str, payload: dict, *, provider: str, model: str, task: str, tag: str | None) -> None:
    s = get_settings()
    if s.cache_enabled:
        _quietly("write", lambda db: db.merge(LLMCacheRow(
            key=key, provider=provider, model=model, task=task, tag=tag, payload=payload, created_at=utcnow(),
            expires_at=utcnow() + timedelta(days=s.llm_cache_ttl_days))))


def forget_idea(tag: str) -> None:
    _quietly("delete", lambda db: db.execute(delete(LLMCacheRow).where(LLMCacheRow.tag == tag)))


def purge_expired() -> None:
    def purge(db):
        for row in (LLMCacheRow, SearchCacheRow):
            db.execute(delete(row).where(row.expires_at <= utcnow()))

    _quietly("purge", purge)


# ------------------------------------------------------------------ sharing identical requests


class _Call:
    def __init__(self, task: asyncio.Task):
        self.task = task
        self.waiters = 0


class SingleFlight:
    """Concurrent requests with the same key share one call. It stops if nobody is left waiting."""

    def __init__(self) -> None:
        self._loops: WeakKeyDictionary[Any, dict[str, _Call]] = WeakKeyDictionary()

    async def run(self, key: str, fn: Callable[[], Awaitable[Any]]) -> tuple[Any, bool]:
        """(result, shared): shared is True if another caller had already started it."""
        calls = self._loops.setdefault(asyncio.get_running_loop(), {})
        call = calls.get(key)
        shared = call is not None
        if call is None:
            call = calls[key] = _Call(asyncio.ensure_future(fn()))

            def done(task: asyncio.Task) -> None:
                calls.pop(key, None)
                if not task.cancelled():
                    task.exception()  # mark as seen

            call.task.add_done_callback(done)
        call.waiters += 1
        try:
            return await asyncio.shield(call.task), shared
        finally:
            call.waiters -= 1
            if call.waiters == 0 and not call.task.done():
                call.task.cancel()


_search_flight = SingleFlight()


async def cached_search(adapter: Adapter, client: httpx.AsyncClient, query: str, limit: int, force_refresh: bool = False) -> tuple[list[RawResult], bool]:
    """(results, from_cache). Results keep the time they were really retrieved."""
    if not adapter.cacheable:  # test doubles must never reach the cache
        return await adapter.search(client, query, limit), False
    key = search_key(adapter, query, limit)
    if not force_refresh:
        saved = _read_search(key)
        if saved:
            return saved, True

    async def live() -> list[RawResult]:
        results = await adapter.search(client, query, limit)
        now = utcnow()
        for r in results:
            r.retrieved_at = now
        if results:  # an empty answer may be a hiccup, so it is not saved
            _write_search(key, adapter.provider, results)
        return results

    results, _ = await _search_flight.run(key, live)
    return results, False


def _read_search(key: str) -> list[RawResult] | None:
    from .research.adapters.base import RawResult

    if not get_settings().cache_enabled:
        return None

    def read(db):
        row = db.get(SearchCacheRow, key)
        if not row or row.expires_at.replace(tzinfo=timezone.utc) <= utcnow():
            return None
        return [RawResult(**{**r, "retrieved_at": row.retrieved_at.replace(tzinfo=timezone.utc)}) for r in row.payload]

    return _quietly("read", read)


def _write_search(key: str, provider: str, results: list[RawResult]) -> None:
    s = get_settings()
    if s.cache_enabled:
        payload = [{k: v for k, v in asdict(r).items() if k != "retrieved_at"} for r in results]
        _quietly("write", lambda db: db.merge(SearchCacheRow(
            key=key, provider=provider, payload=payload, retrieved_at=results[0].retrieved_at,
            expires_at=utcnow() + timedelta(hours=s.search_cache_ttl_hours))))


# ------------------------------------------------------------------ full pages


def get_page(url: str) -> str | None:
    if not get_settings().cache_enabled:
        return None

    def read(db):
        row = db.get(SearchCacheRow, _digest("page", url))
        return row.payload[0]["text"] if row and row.expires_at.replace(tzinfo=timezone.utc) > utcnow() else None

    return _quietly("read", read)


def put_page(url: str, text: str) -> None:
    s = get_settings()
    if s.cache_enabled:
        _quietly("write", lambda db: db.merge(SearchCacheRow(
            key=_digest("page", url), provider="page", payload=[{"text": text}], retrieved_at=utcnow(),
            expires_at=utcnow() + timedelta(hours=s.search_cache_ttl_hours))))
