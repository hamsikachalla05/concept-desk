"""One live research run per recorded idea, with no cached searches or model answers.
Keys come from the app's own settings; nothing secret is printed. Writes the report JSON and a timing line.
    python live_run.py OUTDIR KEY [KEY ...]   (run from backend/)"""
import asyncio, gzip, json, os, sys, time
OUT = sys.argv[1]
os.environ["DATABASE_URL"] = f"sqlite:///{OUT}/live.db"
sys.path.insert(0, ".")
from app.db import init_db
from app.research.pipeline import ResearchPipeline, research_failure
from app.schemas import IdeaIn

FIX = json.load(gzip.open("tests/fixtures/five_reports_20261212.json.gz"))


async def one(key):
    idea = IdeaIn.model_validate(FIX[key]["idea"])
    stages = []
    t0 = time.perf_counter()

    async def progress(stage, status, message):
        stages.append((round(time.perf_counter() - t0, 1), stage, status))

    pipe = ResearchPipeline(progress=progress)
    pipe.force_refresh = True
    rep = await pipe.run(idea)
    secs = time.perf_counter() - t0
    g = rep.generation
    line = {"key": key, "seconds": round(secs, 1), "mode": rep.mode, "sources": len(rep.sources), "failure": research_failure(rep),
            "tokens": g.total_tokens if g else 0, "tokens_in": g.input_tokens if g else 0, "tokens_out": g.output_tokens if g else 0,
            "calls": [(c.task, c.provider, c.model, c.outcome, c.total_tokens, c.latency_ms) for c in (g.calls if g else [])],
            "stages": stages}
    open(f"{OUT}/{key}.json", "w", encoding="utf-8").write(rep.model_dump_json(indent=1))
    print(json.dumps(line), flush=True)
    with open(f"{OUT}/runs.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(line) + "\n")


async def main():
    init_db()
    for key in sys.argv[2:]:
        try:
            await one(key)
        except Exception as exc:  # noqa: BLE001
            print(json.dumps({"key": key, "error": type(exc).__name__}), flush=True)


asyncio.run(main())
