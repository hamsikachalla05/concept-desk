# Concept Desk: handover for the beta work

This file lets a coding agent pick up the beta work without repeating anything already done. Keep it up to date and
commit it at each major checkpoint. The detailed log of steps and measurements is in `docs/BETA_CHECKPOINT.md`. The
original plan is in `docs/BETA_PLAN.md`, and the audit is in `docs/STABILITY_AUDIT.md`.

## Standing rules (from the owner)

- Do not merge, push or deploy without the owner's explicit approval. Report results and limitations first.
- Never read, print or commit API keys, `.env` values or other secrets.
- No Claude or AI attribution in commits.
- Avoid unnecessary live API calls. Do not repeat audits or live runs that are already saved (see below), and say when a live run is made.
- No new dependencies without approval. Never switch automatically to paid models or services.
- Scope is frozen: no scoring work, no new features, no methodology experiments.
- Research quality comes first. A thorough 60-second report is better than a superficial 30-second one.
- Commit each finished step locally, and keep `docs/BETA_CHECKPOINT.md` and this file current.
- Do not modify the original resume-analyzer repository.

## Branch and state

- Branch: `stability`, local only and never pushed. Its base is `eval-v2`; `main` is the default branch.
- Uncommitted changes: none in the project, apart from what is listed under "Known loose ends".
- The numerical scoring work is archived, not deleted:
  - branch `archive/numerical-scoring`;
  - tag `scoring-v2-final`, at 5606880.
  - The code that computed the old scores is still in the tree, because older saved reports have scores and the `v1`/`v2` engines remain selectable for tests.

## Completed (commit hashes)

| Commit | What |
|---|---|
| dbba5cd | Stability audit (measured root causes) and beta plan |
| 60ce5ad | Research fixes: source ids are never reused after a drop; a product must cite its own page; a component mentioned in a source no longer raises its method overlap |
| 8f624d7 | Stability: <ul><li>time limits on every request, including stalled bodies (reads retried once, writes never);</li><li>polling stops when the page changes;</li><li>each report button has its own busy state;</li><li>a keep-alive agent on the Vite proxy (fixes the 3–29% stalls);</li><li>PDF export is cached (16 MB, forgotten on delete) and renders one at a time, answering 503 with Retry-After when busy;</li><li>stemming is cached;</li><li>remote-database commits run off the event loop.</li></ul> |
| 7341147 | Capacity and budgets: <ul><li>`MAX_CONCURRENT_REPORTS=2`, answering a friendly 503 with Retry-After 60 before any allowance is used;</li><li>`LIMIT_LLM_TOKENS_PER_MONTH`, which counts every attempt, failed calls and fallbacks included;</li><li>`LLM_FREE_MODELS_ONLY`, which refuses OpenRouter model ids without `:free`;</li><li>aggregate statistics in the usage table;</li><li>`GET /api/admin/stats`, which exists only when `ADMIN_TOKEN` (24+ characters) is set, compares it in constant time, answers 404 otherwise, and refuses requests that carry Origin or Sec-Fetch-Site.</li></ul> |
| 932049e | Slide decks are read as slides: <ul><li>detected by landscape pages and short, title-led slides;</li><li>fields are taken from slide titles;</li><li>diagrams, charts and tables are named as such;</li><li>agenda, closing slides, title-slide team lines and branding are left out;</li><li>other slides go into the notes;</li><li>the AI draft is told it is reading a deck.</li></ul> |
| 13c54bb | Qualitative engine (default `EVALUATION_ENGINE=qualitative`, methodology `2026-12-13.q1`): the synthesis call writes five sections instead of criterion ratings, and the code checks citations, roles and wording (`backend/app/research/sections.py`) |
| c4c11a5 | Checkpoint file and saved quality-run results |
| 0070675 | Web report and PDF show the five sections; old score-based reports are marked, and their scores are kept collapsed as historical |
| 7a61d15 | This handover file |
| 4c8f776 | HTTPS certificate checks no longer depend on TLS key logging; analysis and upload failures name the stage that failed |
| 7c2b3a0 | Optional `Report.quality` field (`app/research/quality.py`): candidate sources, sources the model actually classified, request groups that succeeded, missing or repaired sections. One targeted `repair` call (25 s limit) may fill missing section fields without replacing valid ones. New reports drop the overall difficulty rating from feasibility. See `docs/ARCHITECTURE.md` |
| 5038533 | Model capacity catalogue (`app/llm/budgets.py`: context, completion and per-minute allowances per `provider:model`, overridable with `LLM_CAPABILITIES`). Interpretation first tries one request for all sources; only omitted or failed groups are retried in smaller web, paper or repository batches (`app/research/batching.py`, at most `LLM_MAX_EVIDENCE_BATCHES=8`). `LLM_STRONG_INTERPRETATION` allows a stronger free model as a second attempt |
| bf7f4d2 | Handover updated |
| 4de9f14, 0da6e90 | The demo report (Petal Clinic, fictional) shows the five sections; the old scored demo stays as a frontend test fixture. Fix: the batched interpretation dropped stated needs quoted from papers |
| ca75bad | Interpretation output limit 4,096 → 8,192 tokens: large evidence sets were cut off and then retried on every fallback model (GCACE 141 s) |
| a1880a0 | `scripts/bench_memory.py` |

## Architectural decisions and reasons

1. **Three model calls are kept: understand → interpret → synthesise.** The plan proposed folding the writing into the
   interpret call. That would make the model write before the code checks competitor quotes, source identity and URLs, and page
   content, and those checks run between interpret and synthesise. Following the owner's rule ("keep a third call rather than lose
   quality"), only the scoring was removed from the third call, and the five sections replace it. Same-evidence measurements:
   the synthesis call fell from 9.1–9.6k to 6.5–7.5k tokens, and it took 14–29 s, against 15–22 s before.
2. **No ratings anywhere in new reports.**
   - `Report.scores` is `[]` for methodology q1.
   - `Report.sections` holds the five `QualitativeSection`s: assessment, cited evidence with a role (direct competitor, partial overlap,
     transferable research, background), limitations, recommendations, and proposed versus demonstrated contribution for originality.
   - Roles are checked against the per-source comparison from the interpret call. Sharing a domain, words or one technique never makes
     a direct competitor.
   - Overclaims (novel, first, publishable), grade wording, "X lacks Y" statements and absence claims contradicted by a source are removed
     and logged as validation notes.
   - Failed searches are stated as insufficient evidence, never as confirmed absence.
   - Without a model, the sections are written from the retrieved data alone and say so.
3. **Old reports are never rescored.**
   - `with_notices` adds the "earlier method" notice.
   - The UI and PDF show their scores only in a collapsed "Earlier scores (historical)" section.
4. **Interpretation coverage is reported, not invented** (7c2b3a0, 5038533). When a model request fails or a time budget
   runs out, the affected sources are left unclassified and the report's `quality` field says so; there is no guess. The extra
   batched and repair requests are model calls too, so they count toward the daily and monthly token budgets like any other.
5. **Free tier.** Use one process and one worker (hourly limits and running reports live in memory), with Postgres (Supabase) for
   persistence, because Render's disk is ephemeral. Retention stays at 180 days.

## Remaining tasks, in priority order

1. **Re-measure latency under normal provider conditions.** This is the only open quality item, and it is the owner's call when.
   - The 13 Dec after runs took 66–130 s, against the 30–60 s target. Gemini was returning HTTP 503s and slow answers during them.
     See `docs/quality/LIVE_COMPARISON_20261213.md`.
   - Run, from `backend/`: `python scripts/quality_live_run.py <NEW_OUTDIR> concept gcace peak velnora foodwaste`. It costs about 110k tokens.
   - Check the 60 s synthesis timeout. When Gemini fails slowly it costs up to 60 s before the OpenRouter fallback, which answered in 17–26 s.
     The setting is `LLM_TASK_TIMEOUTS` `synthesise=60`. Lowering it is a trade-off: a slow but successful Gemini answer took 42 s.
     Ask the owner before changing it.
2. **Watch item: coverage varies between live runs.** The understand call words the searches differently each run.
   - In the after runs, Concept Desk had 1 paper against 6 before, and Velnora 4 against 8.
   - On the same evidence, the current code gives identical retrieval, so this is not attributed to the change.
   - If the re-measurement shows the same drop, look at the academic queries (`profile.search_queries`).
3. **Production steps for the owner** (see "Free-tier deployment" below), then the final go/no-go.

Done since the plan:
- the live after runs (see the comparison doc);
- the demo report with sections (4de9f14);
- the 512 MB benchmark (a1880a0; results below);
- the browser end-to-end test (results below);
- the full regression run.

## Live quality comparison: acceptance criteria (after runs done 13 Dec 2026; results in `docs/quality/LIVE_COMPARISON_20261213.md`)

- **Ideas:** Concept Desk (`concept`), GCACE (`gcace`), PEAKWATCH (`peak`), Velnora (`velnora`), food waste (`foodwaste`).
- **"Before" runs (done, do not repeat):**
  - five live runs on 13 Dec 2026 with the old v2 engine, caches bypassed;
  - 40–61 s and 17.6–20.8k tokens each, all on Gemini.
  - Stored in `docs/quality/runs_20261213.json.gz`:
    - `before_live`: the reports;
    - `before_live_runs`: timings, tokens and calls;
    - `fixed`: same-evidence replays.
  - Searches and model answers are in `backend/tests/fixtures/live_before_20261213.json.gz`.
- **Compare, per idea:**
  - relevant source coverage: sources, products, papers (direct and background), repositories;
  - closest existing work;
  - citation accuracy: every cited id exists, quotes are found in the source, roles agree with the comparison;
  - factual consistency: no contradicted absence claims and no overclaims;
  - analytical depth: words, distinct sources cited, limitations, recommendations;
  - latency and tokens.
- **No regression is allowed.** Any drop in coverage, closest-match quality, citation accuracy or depth must be flagged and fixed (or a
  call restored) before the beta is called ready. Run-to-run variation can be judged against `fixed.velnora_before2` and
  `fixed.peak_before2`, which are the old prompt re-run on the same evidence.
- **Velnora length check:** on fixed evidence, the new synthesis text was 803 words, against 881 and 917 in two old-prompt runs.
  Strategy and risk counts are back to the old level after a prompt fix.
  - **Live result:** 1,169 words, against 917 before. Passed.
- **After runs (done; do not repeat unless re-measuring latency):** stored in `docs/quality/runs_after_20261213.json.gz`.
  - Depth and citation accuracy improved for all five ideas.
  - Latency was over the target; see task 1 above.

## Tests: commands and latest results

- **Backend** (from `backend/`): `.venv/Scripts/python -m pytest -q -p no:cacheprovider`.
  - Latest result (at ca75bad, 13 Dec 2026): **725 passed**, about 2 min 16 s.
  - The default test engine is `v1` (`tests/conftest.py`). Qualitative tests set it themselves.
- **Offline replays:**
  - `tests/test_qualitative.py`: five ideas, recorded evidence and answers, sections checked, retrieval unchanged;
  - `tests/test_evaluation_v2_replay.py`: the old engine.
- **Frontend** (from `frontend/`): `npx vitest run` gives **28 passed**; `npx tsc -b` is clean (at ca75bad).
- **Memory** (from `backend/`): `python -m scripts.bench_memory [report|reports|upload|export]`. It runs offline.
  - 13 Dec, measured on Windows, with two reports, a 30-page scanned upload with OCR, and an export all at once:
    - server process peak **128 MB** (103 MB just after import);
    - PDF worker peak **94 MB**;
    - sum **222 MB**.
  - Stored report JSON is 107–145 KB.
  - Linux RSS on Render was not measured.
- **Browser end-to-end:** headless Chrome over CDP against the real API, with replayed research (no API calls). The harness is in the
  session scratchpad (`audit/cdp.mjs`, `s_e2e_beta.mjs`, `e2e_server.py`), so it may not survive. Results on 13 Dec:
  - two reports started (202); the third got 503 with Retry-After 60 and the friendly message;
  - in-app navigation took 15–130 ms while two reports ran, with no errors;
  - the report shows the Assessment with five parts, proposed versus demonstrated, no "/100" and no earlier-scores section;
  - the PDF took 678 ms, then 77 ms from the cache;
  - `/example` shows the five sections;
  - statistics counted started, completed, exports and capacity rejections.
- **Same-evidence comparison script:** `backend/scripts/quality_replay.py`.
  - `record` builds the fixture.
  - `compare KEYS` runs one live synthesis call each.
  - `variance KEYS` re-runs the old prompt.
  - It writes its outputs next to the script's folder; adjust the path if needed.
- **Known failures:** none.
- **Skipped test:** the scanned-deck test needs Tesseract. It runs only where Tesseract is installed; it is installed on this machine.

## Free-tier deployment requirements and blockers (none done; each needs the owner)

- **Render free tier (512 MB):**
  - start with `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1 --no-proxy-headers`;
  - set `MAX_CONCURRENT_REPORTS=2`, `PDF_MAX_WORKERS=1` and `PDF_RENDER_SLOTS=1`;
  - the memory benchmark was run locally (222 MB summed peak, see Tests); Render itself is unmeasured;
  - cold starts of about 30–60 s after idle need a "waking up" message or an accepted delay.
- **OCR memory:** measured locally at 128 MB (server) + 94 MB (OCR worker) with everything at once; earlier single PDFs peaked at up to about 115 MB. It should fit in 512 MB, but confirm on Render,
  and confirm Tesseract is available on Render; without it, scanned pages are flagged rather than read.
- **Vercel:** `vercel.json` must point `/api` at the real Render URL.
- **Supabase:** apply migration 0004. Set `DATABASE_URL` to Postgres, because SQLite would lose limits and stats on each restart.
- **CORS_ORIGINS:** set it to the Vercel domain only. Set `TRUSTED_PROXY_HOPS` as in `docs/DEPLOYMENT.md`.
- **Key rotation:** rotate every provider key before launch. Use Gemini and Groq keys from accounts **without billing enabled** and
  OpenRouter `:free` models only, so that a used-up quota is an error, never a charge.
- **Budgets:** review `LIMIT_LLM_TOKENS_PER_DAY` (250k), `LIMIT_PDF_TOKENS_PER_DAY` (100k) and `LIMIT_LLM_TOKENS_PER_MONTH` (5M) against
  the providers' free quotas. A live report used 17.8k–25.8k tokens on 13 Dec, when fallbacks happened.
  - **Estimate:** the token budgets, not memory, limit capacity.
  - 250k a day allows about 10–14 reports a day.
  - 5M a month allows about 200–280 reports a month, which is about 7–9 a day on average.
  - Storage at about 0.15 MB per report with 180-day retention: about 2,500 reports, roughly 400 MB with sources and caches.
    This is close to Supabase's free 500 MB, so watch it.
- **Analytics:** set `ADMIN_TOKEN` (24+ random characters). Without it, `/api/admin/stats` does not exist. Read it with curl only.

## Known loose ends

- `docs/BETA_PLAN.md` still describes two calls. The decision above supersedes it.
- Local servers the owner may have running: the API on 8000 and Vite dev on 5173. The API on 8000 was started before these changes, so it
  runs older code until it is restarted. The Vite dev server reloads its config by itself.
