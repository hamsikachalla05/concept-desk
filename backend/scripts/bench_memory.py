"""Peak memory with the free-tier worst case at once: two reports, one PDF upload and one PDF export.

    python -m scripts.bench_memory            # from backend/; offline, no API calls

The two reports replay recorded live runs (the real searches and model answers of 13 Dec 2026) through the
real pipeline, so the evidence, registry, checks and report are full size; only the network is replaced.
The upload is the worst-case 30-page scanned PDF from bench_pdf, read by the real worker process (with OCR if
Tesseract is installed). The export renders the largest of the replayed reports. Everything runs in this one
process, as on the server (one process, one worker), so this process's peak plus the PDF worker's peak is
what a 512 MB instance has to hold. Prints MB; nothing is written except the worker's temporary folder.
"""

from __future__ import annotations

import asyncio
import gzip
import io
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/bench.db"
os.environ["EVALUATION_ENGINE"] = "qualitative"
os.environ.setdefault("LOG_LEVEL", "WARNING")


def mb() -> tuple[float, float]:
    """(current, peak) memory of this process, in MB."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class PMC(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                        ("WorkingSetSize", ctypes.c_size_t), ("a", ctypes.c_size_t), ("b", ctypes.c_size_t), ("c", ctypes.c_size_t),
                        ("d", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
        pmc = PMC()
        pmc.cb = ctypes.sizeof(PMC)
        k32, psapi = ctypes.WinDLL("kernel32"), ctypes.WinDLL("psapi")
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
        psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb)
        return pmc.WorkingSetSize / 2**20, pmc.PeakWorkingSetSize / 2**20
    import resource
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    cur = int(open("/proc/self/statm").read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 2**20
    return cur, peak


async def main() -> None:
    t0 = time.perf_counter()
    import app.main  # noqa: F401  - everything the server imports
    from app.db import init_db
    init_db()
    base = mb()
    print(f"server imported: {base[0]:.0f} MB now, {base[1]:.0f} MB peak")

    from app.report.exports import ExportCache
    from app.report.notices import with_notices
    from app.report.pdf import render_pdf
    from app.research.fakes import FakeLLM
    from app.research.pipeline import ResearchPipeline
    from app.routers.uploads import _cfg
    from app.schemas import IdeaIn
    from app.uploads.worker import run_blocking
    from test_qualitative import _adapters

    data = json.loads(gzip.decompress((ROOT / "tests" / "fixtures" / "live_before_20261213.json.gz").read_bytes()))
    keys = sorted(data, key=lambda k: -len(json.dumps(data[k])))[:2]  # the two largest evidence sets

    async def report(key):
        d = data[key]
        return await ResearchPipeline(adapters=_adapters(d), llm=FakeLLM({k: v for k, v in d["model"].items() if v}),
                                      verify_urls=False).run(IdeaIn(**d["idea"]))

    # The worst-case upload: 30 scanned pages, OCR on every page, as bench_pdf builds it. Built in another process,
    # because drawing 30 page images takes several hundred MB that the server never holds (it receives the file).
    import subprocess
    path = Path(tempfile.mkdtemp()) / "scanned30.pdf"
    subprocess.run([sys.executable, "-c", (
        "import sys; sys.path.insert(0, 'tests'); import pdf_factory as pf; "
        "lines = ['Lecture to Flashcards: a study app for university students.', "
        "'Students forget most of a lecture within a week, and rewriting notes takes hours.'] * 7; "
        f"open(r'{path}', 'wb').write(pf.build([{{'scan': pf.text_picture(lines, size=(1700, 2200), font=40)}} for _ in range(30)]))")],
        cwd=ROOT, check=True)
    scanned = path.read_bytes()
    print(f"scanned test file: {len(scanned) / 2**20:.1f} MB")
    worker_peak: list[float] = []

    def upload():
        out = run_blocking(scanned, _cfg(), 600)
        if out.stats.get("peak_memory_mb"):
            worker_peak.append(float(out.stats["peak_memory_mb"]))
        return out

    only = sys.argv[1] if len(sys.argv) > 1 else "all"  # one part alone: report, reports, upload, export
    if only != "all":
        t1 = time.perf_counter()
        if only == "report":
            await report(keys[0])
        elif only == "reports":
            await asyncio.gather(report(keys[0]), report(keys[1]))
        elif only == "upload":
            await asyncio.to_thread(upload)
        elif only == "export":
            r = await report(keys[0])
            print(f"after one report: {mb()[1]:.0f} MB peak")
            render_pdf(with_notices(r))
        print(f"{only} alone: {time.perf_counter() - t1:.1f} s, server peak {mb()[1]:.0f} MB, now {mb()[0]:.0f} MB"
              + (f", worker peak {worker_peak[0]:.0f} MB" if worker_peak else ""))
        return
    # Warm-up report, to have something to export while the others run.
    first = await report(keys[0])
    cache = ExportCache()
    t1 = time.perf_counter()
    results = await asyncio.gather(report(keys[0]), report(keys[1]), asyncio.to_thread(upload),
                                   asyncio.to_thread(lambda: render_pdf(with_notices(first))), return_exceptions=True)
    for r in results:
        if isinstance(r, Exception):
            print("failed:", type(r).__name__, r)
    now, peak = mb()
    print(f"two reports + one scanned 30-page upload + one export, at once: {time.perf_counter() - t1:.1f} s")
    print(f"server process: {now:.0f} MB now, {peak:.0f} MB peak")
    print(f"PDF worker process peak: {worker_peak[0]:.0f} MB" if worker_peak else "PDF worker peak: not reported")
    total = peak + (worker_peak[0] if worker_peak else 0)
    print(f"sum of peaks (upper bound on what must fit in 512 MB): {total:.0f} MB")
    sizes = [len(r.model_dump_json()) for r in results[:2] if not isinstance(r, Exception)]
    print(f"stored report size: {', '.join(f'{s / 1024:.0f} KB' for s in sizes)} (JSON, before database compression)")
    del cache
    print(f"total {time.perf_counter() - t0:.1f} s")


if __name__ == "__main__":
    asyncio.run(main())
