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

- `main` (local): `stability` merged into it on 13 Dec 2026 (merge commit cd645f1) after the history sanitisation. On the merged
  `main`: backend 776 passed, frontend 28 passed, `tsc -b` clean, `npm run build` OK, and a browser check (landing page, example
  report, demo PDF export, new-idea form, My Desk, mobile width) with no console errors and no live API calls.
- Nothing pushed: GitHub `main` is still 04e5573. A push of local `main` is a fast-forward of 04e5573 (the rewrite kept that commit).
- Branch `stability` is kept and equals `main` minus the merge commit.
- Branch `report-readability` (local, from `main` at 31807a8): Quick Brief and Deep Research. Not merged, not pushed.
- Uncommitted changes: none in the project, apart from what is listed under "Known loose ends".
- The numerical scoring work is archived, not deleted:
  - branch `archive/numerical-scoring`;
  - tag `scoring-v2-final`, at 90ac346.
  - The code that computed the old scores is still in the tree, because older saved reports have scores and the `v1`/`v2` engines remain selectable for tests.

## Completed (commit hashes)

| Commit | What |
|---|---|
| 7a058c3 | Stability audit (measured root causes) and beta plan |
| 12954bd | Research fixes: source ids are never reused after a drop; a product must cite its own page; a component mentioned in a source no longer raises its method overlap |
| 69b9ddc | Stability: <ul><li>time limits on every request, including stalled bodies (reads retried once, writes never);</li><li>polling stops when the page changes;</li><li>each report button has its own busy state;</li><li>a keep-alive agent on the Vite proxy (fixes the 3–29% stalls);</li><li>PDF export is cached (16 MB, forgotten on delete) and renders one at a time, answering 503 with Retry-After when busy;</li><li>stemming is cached;</li><li>remote-database commits run off the event loop.</li></ul> |
| 7a82ac8 | Capacity and budgets: <ul><li>`MAX_CONCURRENT_REPORTS=2`, answering a friendly 503 with Retry-After 60 before any allowance is used;</li><li>`LIMIT_LLM_TOKENS_PER_MONTH`, which counts every attempt, failed calls and fallbacks included;</li><li>`LLM_FREE_MODELS_ONLY`, which refuses OpenRouter model ids without `:free`;</li><li>aggregate statistics in the usage table;</li><li>`GET /api/admin/stats`, which exists only when `ADMIN_TOKEN` (24+ characters) is set, compares it in constant time, answers 404 otherwise, and refuses requests that carry Origin or Sec-Fetch-Site.</li></ul> |
| e24375a | Slide decks are read as slides: <ul><li>detected by landscape pages and short, title-led slides;</li><li>fields are taken from slide titles;</li><li>diagrams, charts and tables are named as such;</li><li>agenda, closing slides, title-slide team lines and branding are left out;</li><li>other slides go into the notes;</li><li>the AI draft is told it is reading a deck.</li></ul> |
| 324bbd4 | Qualitative engine (default `EVALUATION_ENGINE=qualitative`, methodology `2026-12-13.q1`): the synthesis call writes five sections instead of criterion ratings, and the code checks citations, roles and wording (`backend/app/research/sections.py`) |
| edb5fd4 | Checkpoint file and saved quality-run results |
| 2409727 | Web report and PDF show the five sections; old score-based reports are marked, and their scores are kept collapsed as historical |
| 8660363 | This handover file |
| b9a7217 | HTTPS certificate checks no longer depend on TLS key logging; analysis and upload failures name the stage that failed |
| e74d103 | Optional `Report.quality` field (`app/research/quality.py`): candidate sources, sources the model actually classified, request groups that succeeded, missing or repaired sections. One targeted `repair` call (25 s limit) may fill missing section fields without replacing valid ones. New reports drop the overall difficulty rating from feasibility. See `docs/ARCHITECTURE.md` |
| d8f51dc | Model capacity catalogue (`app/llm/budgets.py`: context, completion and per-minute allowances per `provider:model`, overridable with `LLM_CAPABILITIES`). Interpretation first tries one request for all sources; only omitted or failed groups are retried in smaller web, paper or repository batches (`app/research/batching.py`, at most `LLM_MAX_EVIDENCE_BATCHES=8`). `LLM_STRONG_INTERPRETATION` allows a stronger free model as a second attempt |
| ebaae70 | Handover updated |
| bb616c5, 52604ed | The demo report (Petal Clinic, fictional) shows the five sections; the old scored demo stays as a frontend test fixture. Fix: the batched interpretation dropped stated needs quoted from papers |
| 11bfd04 | Interpretation output limit 4,096 → 8,192 tokens: large evidence sets were cut off and then retried on every fallback model (GCACE 141 s) |
| afc139e | `scripts/bench_memory.py` |
| afb4d4b | Live before/after comparison (`docs/quality/LIVE_COMPARISON_20261213.md`) |
| 6d7593d | Phase C (Codex): product identities, source-specific evidence; see `docs/PHASE_C.md` |
| d8f197c | Phase D: <ul><li>calibrated claim checks;</li><li>unconfirmed product leads;</li><li>distinct section jobs;</li><li>actionable recommendations;</li><li>a transparency note;</li><li>Semantic Scholar opt-in, off by default, key required.</li></ul>See `docs/PHASE_D.md` |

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
4. **Interpretation coverage is reported, not invented** (e74d103, d8f51dc). When a model request fails or a time budget
   runs out, the affected sources are left unclassified and the report's `quality` field says so; there is no guess. The extra
   batched and repair requests are model calls too, so they count toward the daily and monthly token budgets like any other.
5. **Free tier.** Use one process and one worker (hourly limits and running reports live in memory), with Postgres (Supabase) for
   persistence, because Render's disk is ephemeral. Retention stays at 180 days.

## Report readability: Quick Brief and Deep Research (13 Dec 2026, branch `report-readability`)

- **Deep Research** is the default view when a report opens (owner's change, 13 Dec 2026); **Quick Brief** is the other tab.
- **Quick Brief** It is built by fixed rules in `backend/app/report/brief.py`
  (`build_brief`), only from the saved report. It is added when the report is read (`with_brief`, in the analysis GET and
  `/api/demo/report`) and never stored. It makes no AI call and no search.
- **Contents of the brief:** key finding, whether something similar exists, the 3 closest matches, the strongest
  differentiation, feasibility constraints, the biggest unresolved challenge and other gaps, 3–5 next steps, and compact coverage.
  - Every line is marked as evidence, inference, assumption or missing evidence. There are no scores.
  - The order follows the category: a research lens puts originality first and compares papers first; hardware puts feasibility
    first; social impact puts potential first; everything else uses the commercial lens.
  - Older reports without written sections get a brief from their older fields, and it says so.
- **Deep Research** has the same data in 7 sections:
  1. key findings, with the final assessment folded in and its duplicate lines removed;
  2. overview;
  3. landscape;
  4. originality and opportunities;
  5. feasibility;
  6. action plan;
  7. library and sources.
  The five written sections sit in the groups they belong to, and there is no standalone Assessment section. The "At a glance" card
  that repeated them is gone. In part 3, what exists comes first (products, comparison, open source, papers), then the
  existing-work assessment, then originality and differentiation in part 4; the full PDF uses the same order. Tests check the
  order and that no citation or assessment item is lost, in both the web view and the PDF. The switch
  between the views is client-side only, and a test checks that it makes no fetch.
- **PDFs:** `GET /api/analyses/{id}/pdf?view=brief|deep` (deep is the default) and `/api/demo/report/pdf?view=...`.
  - They are cached per report version and view in the existing export cache, under the same limits.
  - The Brief PDF is 2 pages for the demo and the two benchmark reports. The Deep PDF is 7–12 pages.
- **The example page** is static, so its brief is generated into `frontend/src/data/demo-brief.json` by
  `backend/scripts/write_demo_brief.py`. A test fails if it is out of date.
- **Tests:**
  - `backend/tests/test_quick_brief.py` checks determinism, labels, category lenses, older reports, both PDFs and the cache.
    It also checks that GET and both exports work with the LLM, outgoing HTTP and the pipeline all patched to fail.
  - `frontend/src/brief.test.tsx` checks that Deep Research opens first, the switch without fetching, and that an old report opens Deep.
- **Results:** backend 787 passed, frontend 33 passed, `tsc -b` clean, build OK. A browser check of both views at 1280 px and
  375 px wide found no sideways scrolling. Both demo PDFs exported from a fresh local API.

## LATEST (13 Dec 2026): public beta, no password

- Commit 0622b57 (pushed to `origin/main`, deployed on Vercel and Render) removes the shared `BETA_PASSWORD` gate:
  `frontend/middleware.js` is gone and the backend no longer asks for Basic auth. Anyone with the link can use the site.
  Unchanged: global 20 reports/day, per-browser and concurrency limits, token budgets, cookie sessions and private desks,
  origin (CSRF) checks, server-side keys. `backend/tests/test_public_access.py` covers anonymous access and the origin check.
  Tests at 0622b57: backend 795 passed, frontend 34 passed.
- Live check after deploy: `https://concept-desk.vercel.app/` and `/api/health` answer 200 without a login.
- **"This request did not come from Concept Desk."** Cause: Render's `CORS_ORIGINS` does not contain the site's origin, so
  every POST from the browser (Origin `https://concept-desk.vercel.app`) is refused with 403 (reproduced directly on Render).
  Fix is configuration only: set Render `CORS_ORIGINS` to exactly `https://concept-desk.vercel.app` (no trailing slash; add
  any custom domain comma-separated) and redeploy. A foreign origin must still get 403.
- Fixed 13 Dec 2026: the owner added `CORS_ORIGINS` on Render. Live check afterwards: POST /api/session from the site's
  origin 200, from a foreign origin 403; one live report ("Plant watering reminder", 44 sources) finished, opened on the
  Quick Brief at the top of the page, and its Brief PDF and My Desk list answered 200.
- Cleanup: delete the now unused `BETA_PASSWORD` env var on Render and on Vercel.
- Owner's change, 13 Dec 2026 (frontend only): **Quick Brief is now the default view** for every report (supersedes the
  earlier Deep-first decision below), and the page scrolls to the top when a report opens, when a running report finishes,
  and on each switch between Quick Brief and Deep Research (`ReportView.tsx`; test in `src/brief.test.tsx`).

## CODEX HANDOVER (13 Dec 2026, about 19:25 IST) — read this first

### Repository state
- Branch `main`. HEAD is the commit that adds this section; its parent is a1f8676. `report-readability` points at the same
  commit as `main`.
- The working tree is clean. No rebase, merge or filter-repo is running.
- Remote `origin` is https://github.com/hamsikachalla05/concept-desk.git.
- **Nothing has been pushed or deployed.** Pushing and deploying need the owner's approval.
- Other local branches, rewritten and never pushed: stability dc040f5, research-fixes b376b0b, pdf-upload 78b2e9f, eval-v2,
  archive/numerical-scoring and tag scoring-v2-final c7fed88, ui-redesign 058c8a6. They are not needed for the beta.
- Local servers (started by Claude, local only): API at http://127.0.0.1:8000 (uvicorn on main) and website at http://localhost:5173
  (vite). They can be stopped, or left running.

### GitHub push question (verified read-only, 13 Dec 2026 13:53 UTC)
- `git ls-remote origin` shows only `refs/heads/main` (and HEAD) at **04e5573**. There are no other branches and no tags.
- 04e5573 has the same hash before and after both history rewrites. It is an ancestor of the local `main`
  (`git merge-base --is-ancestor 04e5573 main` succeeds).
- In 04e5573's tree, a search for the original project names and method phrases (GRACE, ALPS, HerNext, the GCACE method
  terms, Sentinel-1, GLOF, glacial) finds only an unrelated author name, "Grace Hopper", in a test, and lock-file hashes. GitHub
  never had the research text.
- **So the only push the beta needs is a normal fast-forward: `git push origin main`.** It needs no force. An earlier message
  of Claude's said a force-push was needed; that was wrong and has been corrected.
- Purging is not needed, because nothing sensitive was ever pushed. (In general, if sensitive commits had been pushed,
  force-pushing would not be enough: the old commits stay reachable by hash until the repository is deleted and recreated, or
  GitHub Support removes cached views.)
- To check again, read-only:
  ```
  git ls-remote origin
  git merge-base --is-ancestor 04e5573 main
  git grep -i -c -E "ALPS|HerNext|Sentinel-1|GLOF" 04e5573
  ```

### Completed tonight (all on main, all tests pass)
1. **Scrub of the two sensitive research proposals: done.**
   - GRACE is now GCACE: its method components were replaced by other public methods in every commit. See "Method scrub"
     below.
   - ALPS-SENTINEL is now PEAKWATCH: its pipeline was replaced by a synthetic one (Sentinel-2 MSI, shadow masking,
     depth-volume, bootstrap uncertainty, inundation mapping). Only the `peak` fixture entries, the tests and the docs changed.
   - The original project names were removed from history.
   - No other idea was changed (HerNext/Velnora, SkinLayer, food waste and the rest).
   - The history scan is clean. One old fixture blob still has the GLOF *problem* wording ("cloud-free optical imagery"). That
     is topic vocabulary and was left on purpose.
   - Backups (all refs, verified):
     - `C:\Users\hamsi\Projects\concept-desk-history-backup-20261213-before-method-scrub.bundle`
     - `C:\Users\hamsi\Projects\concept-desk-history-backup-20261213-before-glof-scrub.bundle`
     - earlier bundles sit next to them.
   - Maps (`method_map.py`, `peak_map.py`) and commit maps are in `private/originals-20261213/` (gitignored). The owner's
     original research files and private backups were not touched.
2. **Quick Brief polish: all 8 points done** (see the section below). Nothing remains.
3. **Deep Research opens by default** for new and existing reports, with Quick Brief as the second tab
   (`frontend/src/components/ReportView.tsx`, `useState<ReportViewMode>('deep')`). A frontend test checks this.
4. **Merged into main** (fast-forward). On main: backend `pytest` 793 passed, frontend `vitest` 34 passed, `tsc -b` clean,
   `npm run build` OK. Nothing remains to merge, test or build.
5. **Limits and quota safeguards:** all present and counted in the database. See section 5 of
   `docs/DEPLOY_CHECKLIST_BETA.md` for file and line references and values.
   - Per browser: 3 reports a day, 6 an hour, and 1 at a time.
   - Everyone together: 20 reports a day.
   - Server: 2 reports at once.
   - Tokens: 250k a day and 5M a month, including retries and fallbacks; after that, reports are evidence-only.
   - Free models only.
   - PDF limits: 3 per browser and 20 for everyone per day, plus 100k draft tokens a day.
   - **What is missing:** there are no user accounts, so "per user" means per browser cookie. Clearing cookies gives a new
     allowance; the global cap still holds. This is acceptable for 5–8 invited friends.
6. **Deployment checklist:** `docs/DEPLOY_CHECKLIST_BETA.md`. It covers key rotation, Supabase migrations 0001–0004, the
   DATABASE_URL format, Render (Docker runtime recommended, because of Tesseract), all environment variable names, Vercel and
   `vercel.json`, smoke tests, inviting friends and rollback.

### Environment variable names (Render; values only in the dashboard)
- Required: `APP_ENV=production`, `DATABASE_URL`, `CORS_ORIGINS`, `BEHIND_VERCEL_FORWARD=true`, `TRUSTED_PROXY_HOPS=0`,
  `ADMIN_TOKEN` (24 characters or more), `DATA_RETENTION_DAYS=180`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `GROQ_API_KEY`,
  `OPENROUTER_API_KEY`, `TAVILY_API_KEY`, `CONCEPT_DESK_GITHUB_TOKEN`, `SEMANTIC_SCHOLAR_ENABLED=false`.
- Optional: `OPENALEX_API_KEY`, `OPENALEX_MAILTO`, `TESSERACT_CMD`, `LIMIT_*`, `MAX_CONCURRENT_REPORTS`.
- The full list of what the code reads is in `backend/.env.example` and `backend/app/config.py`.
- `render.yaml` lacks `ADMIN_TOKEN` and uses the Python runtime, which has no OCR. Add `ADMIN_TOKEN` in the dashboard, or switch
  to Docker.

### Known bugs, blockers and deferred items
- **Blocker:** none for the beta. The owner must approve the push, rotate the keys and create the Supabase, Render and Vercel
  projects.
- **Deferred:** the five SkinLayer targeted fixes (see "Targeted fixes (deferred…)" below). That report came from an API
  process older than the Phase D code.
- Live speed was not re-measured after Phase D and the readability work. No live calls were made tonight.
- Free-tier capacity:
  - Render 512 MB: keep `MAX_CONCURRENT_REPORTS=2`; the service sleeps when idle.
  - Supabase free: 500 MB database; reports are kept 180 days.
- **Keys:** rotate every key that was ever in a local `.env` before deploying, and use accounts without billing.

### Exact next steps, in priority order
1. The owner approves the push. Then run `git push origin main` (a fast-forward, no force).
2. Rotate the keys and turn billing off (checklist §0).
3. Supabase: create the project and run migrations 0001→0004 (§1).
4. Render: Docker runtime, root `backend`, the environment variables above, health check at `/api/health` (§2).
5. Vercel: root `frontend`, check that the Render URL in `frontend/vercel.json` matches, deploy, then set `CORS_ORIGINS` on
   Render (§3).
6. Smoke tests, with one real report only (§4).
7. Invite the friends (§6).

## Quick Brief polish (owner's review of the research-proposal brief, 13 Dec 2026)

These are fixed rules in `backend/app/report/brief.py` and apply to every category:
- **Key finding:** the decision line, or else the summary's own conclusion. It is never a line that repeats the similarity or
  differentiation text. Hedges are kept as written, and the label still comes from the source field.
- **Next steps:** prefixes such as "Proposed:" are dropped. A step that says much the same as an earlier one, or aims at the
  same sources with similar words, is merged into it. When a step leans on a paper that was read only from its abstract,
  "Read the full text of S… first" goes to the top.
- **Gaps:** one line per limitation. Abstract-only reading and a limited search each appear once, whatever the wording.
- **Coverage:** for example "AI analysed 51 of 51 retrieved candidate sources, from their titles, abstracts and excerpts". The
  enabled search services are counted on their own ("All 3 enabled search services completed"). Failed services and services
  not enabled are listed separately.
- **Formatting:** text uses plain hyphens and spaces. In the PDF, full titles and URLs wrap instead of being cut off, there is no
  "NEXT STEP" label, and labels have proper spacing (in the web view too).
- **Tests:** 6 new ones in `backend/tests/test_quick_brief.py`; backend 793 passed, frontend 34 passed.

## Targeted fixes (deferred; recorded 13 Dec 2026, from a second SkinLayer report)

These are deferred and outside the readability work's scope.
1. **"SkinLayer Studio"**, an unrelated 3D modelling tool, was kept as an "alternative" because of name similarity. Identity
   resolution should require functional overlap, not a name match.
2. **The feature matrix** (keyword "mentioned / not found" per competitor) contradicts capabilities described elsewhere in the
   report.
3. **Market gaps** sometimes describe functionality that competitors already offer.
4. **Evidence labels** are duplicated or conflict in some sections.
5. **Semantic Scholar was still queried.** That report (analysis 27f13667, made 13 Dec 2026 13:00 UTC) came from the local API
   process started at 16:10 IST. That was before the Phase D commit (17:48 IST, which made Scholar opt-in), and the process runs
   without reload, so it was the older backend. The current code has `semantic_scholar_enabled` False by default, and `.env` does
   not set it. A restart of the local API applies this.

The Quick Brief of that report does not show SkinLayer Studio: its closest three come from the written analysis's
direct-competitor roles. Its gaps are about missing user and accuracy evidence, not features that competitors have.

## Remaining tasks, in priority order

The full deploy-readiness checklist is at the end of `docs/PHASE_D.md`.
1. **Owner decisions:**
   - merge `stability` into `main`, then re-run all tests and the browser end-to-end test on the merge;
   - ~~private test data in git history~~: done 13 Dec 2026 — history rewritten and fixtures sanitised; see "History sanitisation" below.
2. **Live speed re-measurement on a normal provider day:** about 110k tokens, only with the owner's go-ahead. The last runs took
   66–130 s against the 30–60 s target.
3. **Production steps for the owner:** key rotation, accounts without billing, Supabase migrations 0001–0004, the Render and Vercel
   settings, and a memory and OCR check on Render.

Private benchmark reports and PDFs live in `private/` (gitignored), for example `private/benchmarks/phase_d_20261213/`. Never commit
them.

## History sanitisation (13 Dec 2026)

The owner approved rewriting the local history before merging `stability` into `main`.

- **Backups, made first:**
  - `../concept-desk-history-backup-20261213.bundle` (all branches and tags; verified with `git bundle verify`);
  - `../concept-desk-backup-20261213-before-history-rewrite` (a full folder copy, including `private/`, `.env` files and Codex's snapshot refs).
- **Originals kept locally:** `private/originals-20261213/` (gitignored) holds the original fixtures, both report bundles and the full old→new commit map.
  The benchmark PDFs stay in `private/benchmarks/phase_d_20261213/`.
- **What changed in every commit of every branch and tag:**
  - The four private test submissions are pseudonymised: the research proposal → GCACE (key `gcace`), HerNext → Velnora (`velnora`),
    the GLOF proposal → PEAKWATCH (`peak`), and the food-waste title.
  - Their verbatim submission text (and the model's copies of it in recorded profiles) is replaced with a sanitised summary.
  - The proposal's benchmark name, institution and subtitle are replaced in the test PDF factory, tests and docs.
  - `docs/quality/runs_20261213.json.gz` and `docs/quality/runs_after_20261213.json.gz` (full generated reports) are removed from all history.
  - Commit messages are sanitised in the same way.
  - Codex's three snapshot refs (`refs/codex/...`, raw tree snapshots) are deleted.
- **Not changed:** commit 04e5573, the only one on GitHub, had none of this content and keeps its hash. No credentials or `.env`
  files were ever committed (the only key-like strings are a test placeholder and the `.env.example` template).
- **Regression coverage:** the sanitised summaries keep the vocabulary the retrieval rules use, so every recorded replay produces
  the same sources in the same order as before (checked source by source); all 776 backend tests pass on the sanitised fixtures.
- **What remains in git, by design:** the research topics and the public sources found for them (public papers, repositories and
  web pages), and the model's analysis of those sources. If the owner wants no trace of GCACE's topic at all, its recording must
  be removed, which would drop or rewrite at least 27 parametrised replay tests plus GCACE-specific cases in 13 test files.
- Older commits are not guaranteed to pass their own tests after the rewrite, because their fixtures were replaced with the sanitised versions.

| Old | New | Commit |
|---|---|---|
| 0070675 | 2409727 | Web report and PDF show the written assessment; old scores are histori |
| 0da6e90 | 52604ed | Keep stated needs quoted from papers when interpretation is batched |
| 13c54bb | 324bbd4 | Qualitative sections replace scores in the synthesis call |
| 1e65394 | 9911c3b | Evaluation V2: novelty in two families (research; commercial and socia |
| 21d4512 | 77ae277 | Novelty rubric review: findings and a category-specific proposal (no e |
| 3169429 | 5ad9417 | Evaluation V2: novelty calibration |
| 31b910f | 3b3d69e | Evaluation Engine V2: design document and rubrics with anchored rating |
| 33c9ba7 | 5760a5a | Scores follow the evidence when retrieval or model labels vary |
| 4c8f776 | b9a7217 | Keep HTTPS verification independent of TLS key logging and report stag |
| 4de9f14 | bb616c5 | Demo report shows the written assessment instead of scores |
| 5038533 | d8f51dc | Route evidence by model capacity and recover missing interpretations w |
| 5606880 | 90ac346 | Evaluation V2: comparison consistency check; no retry after a slow 503 |
| 5fa51b0 | 36cbb56 | Phase D report: deploy-readiness checklist; handover updated |
| 60ce5ad | 12954bd | Research fixes: never reuse a source id; products must cite their own  |
| 686bd56 | 0e213ee | Merge ui-redesign: website redesign after the Stitch prototype |
| 702b1bb | f4a816e | PDF review: select the best pictures at once; old reports say their sc |
| 72a2ce9 | 5002a12 | Potential counts a stated need once, with criteria by kind of idea |
| 7341147 | 7a82ac8 | Beta capacity: bounded research, monthly budget, free models only, agg |
| 7a61d15 | 8660363 | Handover file for continuing the beta work |
| 7c2b3a0 | e74d103 | Expose interpretation coverage and repair incomplete qualitative secti |
| 81517cf | 5309938 | Research reports: keep to the evidence and the submitter's plan |
| 8c63747 | f137a6d | Evaluation V2: compact scoring answers, contribution hierarchy, provid |
| 8f624d7 | 69b9ddc | Stability: no request can hang a page; cached, bounded PDF export |
| 8ff3f7a | afb4d4b | Live before/after comparison, benchmark and end-to-end results; handov |
| 932049e | e24375a | Read slide decks as slides |
| 9e75b45 | f7aaac5 | PDF upload: keep a research proposal's title, abstract, methods and ca |
| a1880a0 | afc139e | Memory benchmark: measure the server, not the test-file builder |
| b4fac3c | 6d7593d | Phase C: resolve product identities and ground research in source-spec |
| bf7f4d2 | ebaae70 | Handover: record the three newer commits and the latest test results |
| c246bf2 | 0c6d238 | Evaluation Engine V2: rubric-based, evidence-grounded scoring behind E |
| c4c11a5 | edb5fd4 | Checkpoint: record commit of the qualitative engine |
| ca75bad | 11bfd04 | Give interpretation room to answer for every source |
| cb68d72 | bb85ddd | Merge research-fixes: evidence-faithful reports and scoring |
| dbba5cd | 7a058c3 | Stability audit (measurements, root causes, proposed fixes) and beta p |
| e29790d | d8f197c | Phase D: calibrate claim checks, keep product leads, sharpen recommend |
| f778470 | ac1d442 | PDF upload: read PDFs page by page, local OCR, consent-gated AI draft |
| fd22dc5 | eaf73e3 | Evaluation V2: fixes from two live runs |

## Method scrub (13 Dec 2026, second history rewrite)

The owner asked that fixtures, tests and docs reveal no unpublished research method or distinctive technical contribution, while
general topic vocabulary and public sources may stay. The research proposal (GCACE) described its specific combination of methods in
the idea text, in the model's restatements of it and in tests. Each component was replaced everywhere, in every commit, by a
different public method, so the recorded replays still line up:

In the repository it is now built from Bland-Altman analysis, doubly robust estimation, confidence-sequence Page-Hinkley
detectors, change-point estimation, HAZOP, rotating reference judges, probe sets and a benchmark with labelled change points. Its
title is now "GCACE — Grounded, Calibrated, Audited Control for LLM Evaluation". The mapping from the original wording is kept only
in `private/originals-20261213/method_map.py` (gitignored), so this document does not restate the original method.

- The same mapping was applied to the stored search results, so retrieval, relevance and integrity checks behave as before. The
  only application-code changes are two docstrings, plus `hazop` added next to `fmea` in the method-name patterns of
  `backend/app/research/components.py`; FMEA is still recognised.
- PEAKWATCH (a standard MSI, DEM and inundation mapping pipeline), Velnora and the food-waste idea (product ideas) were audited. They
  describe no unpublished method beyond general topic vocabulary, so they were left as they were.
- **Backup first:** `C:\Users\hamsi\Projects\concept-desk-history-backup-20261213-before-method-scrub.bundle` (verified,
  all 11 refs). The full commit map is in `private/originals-20261213/commit-map-method-scrub.txt`.
- **Checks:** no commit, gz fixture or commit message in any branch or tag still contains the original method phrases. Old
  objects are gone. 04e5573 is unchanged, and `main` is still a fast-forward of it. All commit references in the docs were
  updated (table below; the older table above already shows current hashes).
- **Tests after the rewrite:** backend 787 passed, frontend 34 passed, `tsc -b` clean, build OK.

| Ref | Before | After |
|---|---|---|
| main | fe9186c | 31807a8 |
| stability | dc040f5 | ee9cff2 |
| report-readability | 8879758 | 4fe7317 |
| eval-v2, archive/numerical-scoring, tag scoring-v2-final | c7fed88 | 90ac346 |
| pdf-upload | 78b2e9f | f7aaac5 |
| research-fixes | b376b0b | 5002a12 |
| ui-redesign | 058c8a6 | 058c8a6 (unchanged) |
| GitHub origin/main | 04e5573 | 04e5573 (unchanged) |

## Live quality comparison: acceptance criteria (after runs done 13 Dec 2026; results in `docs/quality/LIVE_COMPARISON_20261213.md`)

- **Ideas:** Concept Desk (`concept`), GCACE (`gcace`), PEAKWATCH (`peak`), Velnora (`velnora`), food waste (`foodwaste`).
- **"Before" runs (done, do not repeat):**
  - five live runs on 13 Dec 2026 with the old v2 engine, caches bypassed;
  - 40–61 s and 17.6–20.8k tokens each, all on Gemini.
  - Stored locally in `private/originals-20261213/quality/runs_20261213.json.gz` (private, not in git):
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
- **After runs (done; do not repeat unless re-measuring latency):** stored locally in `private/originals-20261213/quality/runs_after_20261213.json.gz` (private, not in git).
  - Depth and citation accuracy improved for all five ideas.
  - Latency was over the target; see task 1 above.

## Tests: commands and latest results

- **Backend** (from `backend/`): `.venv/Scripts/python -m pytest -q -p no:cacheprovider`.
  - Latest result (at d8f197c, 13 Dec 2026): **776 passed**, about 1 min 45 s.
  - The default test engine is `v1` (`tests/conftest.py`). Qualitative tests set it themselves.
- **Offline replays:**
  - `tests/test_qualitative.py`: five ideas, recorded evidence and answers, sections checked, retrieval unchanged;
  - `tests/test_evaluation_v2_replay.py`: the old engine.
- **Frontend** (from `frontend/`): `npx vitest run` gives **28 passed**; `npx tsc -b` is clean, and `npm run build` succeeds (at d8f197c).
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
