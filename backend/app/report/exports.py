"""Finished PDF exports, kept in memory and rendered a few at a time.

- A report's PDF is made from the saved report only: no AI call is ever involved.
- The same unchanged report is rendered once: later downloads are served from a small in-memory cache keyed
  by (analysis id, completion time). A re-run is a new analysis, so it never gets an old PDF; deleting a report
  removes its PDF. Ownership is checked by the caller before anything is served.
- Rendering is CPU work that holds Python's interpreter lock, so at most `pdf_render_slots` renders run at once.
  More requests wait briefly; if a slot does not free up in time they get a "busy, try again" answer instead
  of slowing every other page down.
- Two downloads of the same report at the same time share one render.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Callable

from ..config import get_settings


class Busy(Exception):
    """No render slot became free in time."""


class ExportCache:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._items: OrderedDict[tuple[str, str], bytes] = OrderedDict()
        self._size = 0
        self._rendering: dict[tuple[str, str], threading.Event] = {}
        self._slots: threading.BoundedSemaphore | None = None
        self.renders = 0  # for tests and stats
        self.hits = 0

    def _slot(self) -> threading.BoundedSemaphore:
        with self._lock:
            if self._slots is None:
                self._slots = threading.BoundedSemaphore(max(1, get_settings().pdf_render_slots))
            return self._slots

    def get(self, analysis_id: str, version: str, render: Callable[[], bytes]) -> bytes:
        key = (analysis_id, version)
        while True:
            with self._lock:
                if key in self._items:
                    self._items.move_to_end(key)
                    self.hits += 1
                    return self._items[key]
                wait = self._rendering.get(key)
                if wait is None:
                    mine = self._rendering[key] = threading.Event()
                    break
            if not wait.wait(get_settings().pdf_render_wait_seconds + 30):
                raise Busy()
        try:
            slot = self._slot()
            if not slot.acquire(timeout=get_settings().pdf_render_wait_seconds):
                raise Busy()
            try:
                data = render()
                self.renders += 1
            finally:
                slot.release()
            self._put(key, data)
            return data
        finally:
            with self._lock:
                self._rendering.pop(key, None)
            mine.set()

    def _put(self, key: tuple[str, str], data: bytes) -> None:
        cap = get_settings().pdf_cache_mb * 1024 * 1024
        if len(data) > cap:
            return
        with self._lock:
            if key in self._items:
                return
            self._items[key] = data
            self._size += len(data)
            while self._size > cap and self._items:
                _, old = self._items.popitem(last=False)
                self._size -= len(old)

    def forget(self, analysis_id: str) -> None:
        with self._lock:
            for key in [k for k in self._items if k[0] == analysis_id]:
                self._size -= len(self._items.pop(key))

    def clear(self) -> None:
        with self._lock:
            self._items.clear()
            self._size = 0
            self._slots = None
            self.renders = self.hits = 0


exports = ExportCache()
