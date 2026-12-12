"""Record completed local reports as an offline test fixture.

For each named analysis, saves the idea as submitted, every search result the run used
(read back from the local search cache) and the three model answers (from the local model
cache). Nothing secret is read: no keys, no desk ids, no session data. Run it soon after the
reports were made, while the caches still hold them.

    python scripts/record_fixtures.py OUT.json.gz KEY=ANALYSIS_ID [KEY=ANALYSIS_ID ...]
"""

from __future__ import annotations

import gzip
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import cache  # noqa: E402
from app.research.adapters.github import GitHubAdapter  # noqa: E402
from app.research.adapters.openalex import OpenAlexAdapter  # noqa: E402
from app.research.adapters.semantic_scholar import SemanticScholarAdapter  # noqa: E402
from app.research.adapters.tavily import TavilyAdapter  # noqa: E402
from app.schemas import IdeaIn  # noqa: E402

ADAPTERS = {a.provider: a for a in (TavilyAdapter(), GitHubAdapter(), OpenAlexAdapter(), SemanticScholarAdapter())}
LIMITS = {"tavily": (6, 5), "github": (8,), "openalex": (6,), "semantic_scholar": (6,)}
MODELS = {"understand": "LLMProfile", "interpret": "LLMInterpretation", "synthesise": "LLMSynthesis"}
IDEA_FIELDS = ("title", "description", "problem", "audience", "solution", "category", "tech_preferences")


def record(db: sqlite3.Connection, analysis_id: str) -> dict:
    row = db.execute(
        f"select {', '.join('i.' + f for f in IDEA_FIELDS)}, a.report from analyses a join ideas i on i.id = a.idea_id where a.id = ?",
        (analysis_id,)).fetchone()
    if not row:
        raise SystemExit(f"no analysis {analysis_id}")
    idea = IdeaIn(**{k: v for k, v in zip(IDEA_FIELDS, row[:-1]) if v})
    report = json.loads(row[-1])
    search: dict[str, dict[str, list]] = {}
    for s in report["limitations"]["searches"]:
        if s["status"] != "ok":
            continue
        for limit in LIMITS[s["provider"]]:
            got = db.execute("select payload from search_cache where key = ?", (cache.search_key(ADAPTERS[s["provider"]], s["query"], limit),)).fetchone()
            if got:
                search.setdefault(s["provider"], {})[s["query"]] = json.loads(got[0])
                break
    model = {}
    tag = cache.idea_fingerprint(idea)
    for task, name in MODELS.items():
        got = db.execute("select payload from llm_cache where tag = ? and task = ? order by created_at desc", (tag, task)).fetchone()
        if got:
            model[name] = json.loads(got[0])
    calls = report.get("generation", {}).get("calls", [])
    return {"idea": idea.model_dump(exclude_none=True), "search": search, "model": model,
            "failed_searches": [(s["provider"], s["query"], s.get("error")) for s in report["limitations"]["searches"] if s["status"] != "ok"],
            "before": {"report": report, "llm_calls": calls}}


def main() -> None:
    out, *pairs = sys.argv[1:]
    db = sqlite3.connect(Path(__file__).resolve().parents[1] / "concept_desk.db")
    data = {k: record(db, v) for k, v in (p.split("=", 1) for p in pairs)}
    Path(out).write_bytes(gzip.compress(json.dumps(data, ensure_ascii=False).encode()))
    for k, d in data.items():
        print(k, {p: len(q) for p, q in d["search"].items()}, sorted(d["model"]))


if __name__ == "__main__":
    main()
