"""Runs the extraction in a separate process with a time limit, one page at a time.

- The web server never parses a PDF itself: a hostile file can only hang or crash the worker.
- The worker sends each page back as soon as it is read, so if the time limit runs out the
  pages already read are kept and the rest are listed as not processed.
- At the time limit the worker is terminated, then killed if it does not stop; its private
  temporary folder (Tesseract's files) is deleted in every case, and leftovers from a crash
  are swept at the next upload.
- Only `pdf_max_workers` workers run at once for the whole server; the rest wait briefly.
"""

from __future__ import annotations

import asyncio
import logging
import multiprocessing as mp
import os
import shutil
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

log = logging.getLogger("concept_desk.uploads")

TEMP_PREFIX = "cd-pdf-"
STALE_SECONDS = 600


@dataclass
class Outcome:
    page_count: int = 0
    pages: list[dict[str, Any]] = field(default_factory=list)
    stats: dict[str, Any] = field(default_factory=dict)
    error: tuple[str, str] | None = None  # (code, message) when the file was refused
    timed_out: bool = False
    crashed: bool = False


def _child(conn, data: bytes, cfg: dict[str, Any], tmp: str) -> None:
    """The worker process. Everything it learns goes back through `conn`; it writes nothing but
    Tesseract's temporary files, into `tmp`."""
    if hasattr(os, "setsid"):  # Linux: its own process group, so Tesseract dies with it (see _stop)
        try:
            os.setsid()
        except OSError:
            pass
    os.environ["TMP"] = os.environ["TEMP"] = os.environ["TMPDIR"] = tmp
    tempfile.tempdir = tmp
    try:
        from .extract import ExtractError, run

        try:
            for kind, payload in run(data, cfg):
                conn.send((kind, payload))
        except ExtractError as exc:
            conn.send(("error", (exc.code, exc.message)))
        except MemoryError:
            conn.send(("error", ("too_complex", "This PDF needs more memory to read than this server allows.")))
        except Exception as exc:  # the file's content, never echoed back
            conn.send(("error", ("damaged", "This file could not be read. It may be damaged or use PDF features we can't read.")))
            conn.send(("log", type(exc).__name__))
    finally:
        try:
            conn.send(("end", None))
        except Exception:
            pass
        conn.close()


def sweep_stale(now: float | None = None) -> int:
    """Delete private temporary folders left by a worker that was killed or crashed."""
    now = now or time.time()
    gone = 0
    for p in Path(tempfile.gettempdir()).glob(f"{TEMP_PREFIX}*"):
        try:
            if p.is_dir() and now - p.stat().st_mtime > STALE_SECONDS:
                shutil.rmtree(p, ignore_errors=True)
                gone += 1
        except OSError:
            pass
    return gone


def _remove(tmp: str) -> None:
    for _ in range(5):  # on Windows a just-killed Tesseract can hold a file for a moment
        shutil.rmtree(tmp, ignore_errors=True)
        if not os.path.exists(tmp):
            return
        time.sleep(0.2)
    log.warning("pdf worker: a temporary folder could not be removed yet; it will be swept later")


def _stop(p, finished: bool) -> None:
    if finished:
        p.join(2)  # it said goodbye: let it exit by itself
    if p.is_alive():
        p.terminate()
        p.join(3)
    if p.is_alive():
        p.kill()
        p.join(3)
    if hasattr(os, "killpg") and p.pid and not finished:
        # A Tesseract started by the worker may still be running in the worker's process group.
        import signal

        try:
            os.killpg(p.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            pass


def run_blocking(data: bytes, cfg: dict[str, Any], timeout: float) -> Outcome:
    """Runs one extraction in a new process. Blocking: call it from a thread."""
    out = Outcome()
    tmp = tempfile.mkdtemp(prefix=TEMP_PREFIX)
    ctx = mp.get_context("spawn")  # a clean process: no copy of the server's memory, sockets or keys
    recv, send = ctx.Pipe(duplex=False)
    p = ctx.Process(target=_child, args=(send, data, cfg, tmp), daemon=True, name="pdf-extract")
    deadline = time.monotonic() + timeout
    finished = False
    try:
        p.start()
        send.close()
        while True:
            left = deadline - time.monotonic()
            if left <= 0 or not recv.poll(left):
                out.timed_out = True
                break
            try:
                kind, payload = recv.recv()
            except (EOFError, OSError):
                out.crashed = True  # the process died without saying goodbye (killed, out of memory)
                break
            if kind == "meta":
                out.page_count = payload["page_count"]
            elif kind == "page":
                out.pages.append(payload)
            elif kind == "stats":
                out.stats = payload
            elif kind == "error":
                out.error = payload
            elif kind == "log":
                log.warning("pdf worker: unexpected %s while reading a PDF", payload)
            elif kind == "end":
                finished = True
                break
    finally:
        _stop(p, finished)
        recv.close()
        _remove(tmp)
    out.stats["exit_code"] = p.exitcode
    return out


class Pool:
    """Bounds how many workers run at once for the whole server."""

    def __init__(self) -> None:
        self._sem: asyncio.Semaphore | None = None
        self._size = 0

    def semaphore(self, size: int) -> asyncio.Semaphore:
        if self._sem is None or self._size != size:
            self._sem, self._size = asyncio.Semaphore(max(1, size)), size
        return self._sem


pool = Pool()


async def extract(data: bytes, cfg: dict[str, Any], timeout: float, workers: int, wait: float) -> Outcome | None:
    """None: every worker stayed busy for `wait` seconds."""
    sem = pool.semaphore(workers)
    try:
        await asyncio.wait_for(sem.acquire(), wait)
    except TimeoutError:
        return None
    try:
        sweep_stale()
        return await asyncio.to_thread(run_blocking, data, cfg, timeout)
    finally:
        sem.release()
