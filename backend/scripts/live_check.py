"""Run the full live research pipeline on a saved idea and print what it retrieved.

Run from the backend folder:  python -m scripts.live_check --title "Concept Desk"

Uses the real adapters, the configured language model and the same HTTP settings as the
app. It reads the idea from the local database; the report is not saved, but search
results and model answers go into the shared cache. No API key is
printed; error messages pass through the same sanitizer the app uses.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import time

from sqlalchemy import select

from app.config import get_settings
from app.db import Idea, init_db, session_scope
from app.http import sanitize
from app.research.pipeline import ResearchPipeline, research_failure
from app.schemas import IdeaIn


def load_idea(title: str) -> IdeaIn:
    init_db()
    db = session_scope()
    try:
        rows = db.scalars(select(Idea).where(Idea.title.ilike(f"%{title}%"))).all()
        if not rows:
            sys.exit(f"No saved idea has a title containing {title!r}.")
        idea = sorted(rows, key=lambda i: i.created_at)[-1]
        fields = {k: getattr(idea, k) for k in IdeaIn.model_fields if hasattr(idea, k)}
        return IdeaIn.model_validate(fields)
    finally:
        db.close()


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--title", required=True)
    args = ap.parse_args()
    logging.basicConfig(level=logging.WARNING, format="  log %(levelname)s %(name)s: %(message)s")

    idea = load_idea(args.title)
    s = get_settings()
    print(f"Idea: {idea.title}")
    print(f"Language model enabled: {s.llm_enabled} | link checks: {s.verify_urls}")

    async def progress(stage: str, status: str, message: str) -> None:
        print(f"  [{stage}] {status}: {message}")

    t0 = time.perf_counter()
    report = await ResearchPipeline(progress=progress).run(idea)
    secs = time.perf_counter() - t0

    print(f"\nFinished in {secs:.0f} s, mode={report.mode}")
    print("\nProviders (queries ok / failed, results returned -> kept):")
    for p in report.limitations.providers:
        print(f"  {p.label:<28} {p.queries_ok}/{p.queries_ok + p.queries_failed} ok, {p.retrieved} returned -> {p.results} kept"
              + (f" | last error: {p.last_error}" if p.last_error else "") + ("" if p.available else f" | not searched: {p.reason}"))
    print("\nSearches:")
    for r in report.limitations.searches:
        print(f"  {r.provider:<16} {r.status:<7} {r.result_count:>2} results {r.duration_ms:>6} ms  {r.query[:60]}"
              + (f"  ERROR: {sanitize(r.error)}" if r.error else ""))
    by_type: dict[str, int] = {}
    for src in report.sources:
        by_type[src.type] = by_type.get(src.type, 0) + 1
    print(f"\nSources kept: {len(report.sources)} {by_type}")
    print(f"Competitors: {len(report.competitors)} | Repositories: {len(report.open_source)} | Papers: {len(report.research)}")
    for c in report.competitors:
        print(f"  competitor: {c.name} ({c.kind}) {c.url}")
    for r in report.open_source:
        print(f"  repo: {r.full_name} {r.url}")
    for p in report.research:
        print(f"  paper: {p.title[:80]} ({p.relationship}) {p.url}")
    print("\nScores:")
    for sc in report.scores:
        print(f"  {sc.key}: {sc.value} ({sc.band}, confidence {sc.confidence})")
    if report.generation:
        g = report.generation
        print(f"\nLanguage models (prompts {g.prompt_version}): {g.total_tokens} tokens ({g.input_tokens} in, {g.output_tokens} out), {g.cache_hits} cache hits")
        for c in g.calls:
            print(f"  {c.task:<11} {c.provider}/{c.model} {c.outcome} {c.total_tokens} tokens {c.latency_ms} ms" + (f" | {c.reason}" if c.reason else ""))
    print(f"Searches answered from cache: {sum(r.cached for r in report.limitations.searches)}")
    print("\nNotes:")
    for n in report.limitations.notes:
        print(f"  - {n}")
    print(f"Validation notes: {len(report.validation)}")
    failure = research_failure(report)
    print("\nRESULT:", "FAILED - " + failure if failure else f"OK - {len(report.sources)} sources retrieved and kept")
    return 1 if failure else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
