"""Fixed-evidence comparison: the same recorded searches and the same recorded understand/interpret answers,
synthesised the old way (recorded answer, scores) and the new way (a live synthesis call, qualitative sections).

    python replay.py record            # build tests/fixtures/live_before_20261213.json.gz from the 'before' live runs
    python replay.py compare KEY...    # replay before (offline) and after (one live synthesis call each)
Run from backend/. No key is printed."""
import asyncio, gzip, json, os, sqlite3, sys, time
Q = os.path.dirname(os.path.abspath(__file__))
os.environ["DATABASE_URL"] = f"sqlite:///{Q}/replay.db"
sys.path.insert(0, ".")
from app import cache
from app.config import get_settings
from app.db import init_db
from app.http import UpstreamError
from app.research.adapters.base import Adapter, RawResult
from app.research.adapters.github import GitHubAdapter
from app.research.adapters.openalex import OpenAlexAdapter
from app.research.adapters.semantic_scholar import SemanticScholarAdapter
from app.research.adapters.tavily import TavilyAdapter
from app.research.fakes import FakeLLM
from app.research.pipeline import ResearchPipeline
from app.schemas import IdeaIn, Report

FIX = "tests/fixtures/live_before_20261213.json.gz"
ADS = {a.provider: a for a in (TavilyAdapter(), GitHubAdapter(), OpenAlexAdapter(), SemanticScholarAdapter())}
MODELS = {"understand": "LLMProfileV2", "interpret": "LLMInterpretationV2", "synthesise": "LLMSynthesisV2"}


def record():
    ideas = json.load(gzip.open("tests/fixtures/five_reports_20261212.json.gz"))
    db = sqlite3.connect(f"{Q}/before/live.db")
    out = {}
    for key in ideas:
        rep = json.load(open(f"{Q}/before/{key}.json", encoding="utf-8"))
        idea = IdeaIn.model_validate(ideas[key]["idea"])
        search, failed = {}, []
        for s in rep["limitations"]["searches"]:
            if s["status"] != "ok":
                failed.append((s["provider"], s["query"], s.get("error")))
                continue
            for limit in range(1, 21):
                got = db.execute("select payload from search_cache where key = ?", (cache.search_key(ADS[s["provider"]], s["query"], limit),)).fetchone()
                if got:
                    search.setdefault(s["provider"], {})[s["query"]] = json.loads(got[0])
                    break
            else:
                print("  missing search", key, s["provider"], s["query"][:50])
        tag = cache.idea_fingerprint(idea)
        model = {}
        for task, name in MODELS.items():
            got = db.execute("select payload from llm_cache where tag = ? and task = ? order by created_at desc", (tag, task)).fetchone()
            model[name] = json.loads(got[0]) if got else None
        out[key] = {"idea": idea.model_dump(exclude_none=True), "search": search, "model": model, "failed_searches": failed,
                    "live": {"seconds": None, "generation": rep.get("generation")}}
        print(key, {p: len(v) for p, v in search.items()}, "failed", len(failed), "models", [k for k, v in model.items() if v])
    with gzip.open(FIX, "wt", encoding="utf-8") as f:
        json.dump(out, f)


class Replay(Adapter):
    def __init__(self, provider, source_type, searches, refused):
        self.provider, self.label, self.source_type, self._searches, self._refused = provider, provider, source_type, searches, refused

    async def search(self, client, query, limit):
        if query in self._refused:
            raise UpstreamError(self.provider, "failed in the recorded run", status=429)
        return [RawResult(r["title"], r["url"], r["excerpt"], dict(r["metadata"]), r["verification"]) for r in self._searches.get(query, [])][:limit]


class Hybrid:
    """Recorded answers for understand and interpret; the real configured model for synthesise."""

    def __init__(self, fake, real):
        self.fake, self.real = fake, real

    def __getattr__(self, name):
        return getattr(self.real, name)

    @property
    def enabled(self):
        return True

    async def generate(self, system, prompt, model, **kw):
        if kw.get("task") == "synthesise":
            return await self.real.generate(system, prompt, model, **kw)
        return await self.fake.generate(system, prompt, model, **kw)


def adapters(d):
    refused = {}
    for p, q, _ in d.get("failed_searches", []):
        refused.setdefault(p, set()).add(q)
    return [Replay(p, t, d["search"].get(p, {}), refused.get(p, set())) for p, t in
            (("tavily", "web"), ("github", "github"), ("openalex", "paper"), ("semantic_scholar", "paper"))]


async def run(key, engine, live):
    from app.llm.client import get_llm
    os.environ["EVALUATION_ENGINE"] = engine
    get_settings.cache_clear()
    d = json.load(gzip.open(FIX))[key]
    fake = FakeLLM({k: v for k, v in d["model"].items() if v and not (live and k.startswith("LLMSynthesis"))})
    llm = Hybrid(fake, get_llm()) if live else fake
    pipe = ResearchPipeline(adapters=adapters(d), llm=llm, verify_urls=False)
    pipe.force_refresh = True
    t0 = time.perf_counter()
    rep = await pipe.run(IdeaIn(**d["idea"]))
    return rep, time.perf_counter() - t0


async def compare(keys):
    init_db()
    for key in keys:
        before, _ = await run(key, "v2", False)
        after, secs = await run(key, "qualitative", True)
        open(f"{Q}/fixed_{key}_before.json", "w", encoding="utf-8").write(before.model_dump_json(indent=1))
        open(f"{Q}/fixed_{key}_after.json", "w", encoding="utf-8").write(after.model_dump_json(indent=1))
        g = after.generation
        print(json.dumps({"key": key, "after_seconds": round(secs, 1), "after_mode": after.mode,
                          "calls": [(c.task, c.provider, c.model, c.outcome, c.input_tokens, c.output_tokens, c.latency_ms) for c in (g.calls if g else [])]}), flush=True)


async def variance(keys):
    """The old synthesis prompt once more, live, on the same evidence: how much one run differs from another."""
    init_db()
    for key in keys:
        rep, secs = await run(key, "v2", True)
        open(f"{Q}/fixed_{key}_before2.json", "w", encoding="utf-8").write(rep.model_dump_json(indent=1))
        g = rep.generation
        print(json.dumps({"key": key, "seconds": round(secs, 1), "calls": [(c.task, c.outcome, c.input_tokens, c.output_tokens, c.latency_ms) for c in g.calls]}), flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "variance":
        asyncio.run(variance(sys.argv[2:]))
    elif sys.argv[1] == "record":
        record()
    else:
        asyncio.run(compare(sys.argv[2:]))
