# Phase D: calibration, writing and transparency

Phase D was started by another coding agent (Codex), which stopped before committing. It was finished and verified on 13 December
2026. Before anything was changed, the uncommitted work was backed up to `../concept-desk-backup-20261213-before-phase-d`.
**No live API calls were made to finish Phase D.** The live figures below come from the two runs Codex had already made.

## What changed

| Area | Files | Change |
|---|---|---|
| Claim checks | `research/relevance.py`, `research/sections.py` | <ul><li>A claim is rejected when it reverses the direction of an effect (reduce becomes increase) or states as certain what the source only hedges (may, could, aims to).</li><li>Sentence-start verbs and initialisms are no longer read as product names.</li><li>A two-sentence repository description counts as one statement.</li><li>A real quotation that is about a different finding no longer certifies a paraphrase: the quotation is dropped, and the item stands on its source ID as a paraphrase.</li></ul> |
| Products and leads | `research/pipeline.py`, `research/relevance.py` | Products named only on directories, articles or unresolved pages are listed under "Unconfirmed leads for follow-up only", with their source IDs. They never become confirmed competitors. Code repositories found by web search are listed separately as possible implementation references. |
| Writing | `llm/prompts.py`, `research/pipeline.py` | <ul><li>Each report part has one stated job: summary, problem and audience, existing work, originality, differentiation, feasibility, potential, MVP and final assessment.</li><li>The audience is no longer sent twice, and a product's description is not sent again when it equals its excerpt.</li><li>Identical sentences and repeated recommendations across sections are removed. A recommendation is kept when it is the section's only one.</li><li>Prompt version `writing-1`, so cached answers from earlier prompts are not reused.</li></ul> |
| Recommendations | `llm/prompts.py`, `research/quality.py` | <ul><li>`ACTION_GUIDE`: one test per uncertainty, naming the assumption, the population or data, a cited comparator, what to measure and what result would change the decision.</li><li>Tests are labelled as proposed.</li><li>No invented thresholds.</li><li>A section whose recommendations are all generic ("do more research", "build an MVP") is sent to the existing one-off repair.</li></ul> |
| Transparency | `research/quality.py` | "Fully AI-analysed" now adds that it describes AI processing of the available candidates only: search coverage may be incomplete, and claims are not independently certified. |
| Semantic Scholar | `config.py`, `http.py`, `adapters/semantic_scholar.py`, `adapters/url_check.py`, `research/pipeline.py`, `scripts/diagnose_sources.py`, `.env.example`, `render.yaml`, docs, frontend wording | See below. |
| Tests | `tests/test_phase_d.py`, `tests/test_scholar_opt_in.py`, plus small updates to `conftest.py`, `test_pipeline.py` and `test_live_regression.py` | Calibration set, leads, wording and repetition checks, Semantic Scholar opt-in, and historical reports. |
| Privacy | `.gitignore` | Adds `private/`. The full benchmark reports and PDFs are kept there, outside git. |

## Semantic Scholar configuration

- **Default:** `SEMANTIC_SCHOLAR_ENABLED=false`.
- **Requirements:** a request is made only when the flag is `true` **and** `SEMANTIC_SCHOLAR_API_KEY` holds a usable key. Blank keys,
  keys with spaces and placeholders are refused.
- **No anonymous use:** there is no unauthenticated fallback. An HTTP client hook refuses any request to `semanticscholar.org`
  without the key, and API redirects are not followed.
- **Primary index:** OpenAlex.
- **When disabled:**
  - no queries are scheduled, no retries are spent and no search records are written;
  - the provider shows as "not searched", with the reason;
  - the report is not marked partial because of it.
- **Web links to `semanticscholar.org` found by web search:** while the provider is off, they are shown as "not checked", rather than
  being wrongly labelled unreachable. This was a defect in Codex's version, fixed here and tested.
- **Saved reports:** reports saved with Semantic Scholar sources still validate and render. This is tested, and the two such reports
  in the local database were rendered to PDF.
- **Kept for later:** the adapter and its parser remain, with a separate cache version, ready for a keyed account.

## Claim verification: calibration-set performance

The figures below are **performance on a calibration set, not an independently established accuracy.** The 24 labelled
examples in `tests/test_phase_d.py` were used while the validator was revised. A held-out set would be needed for an unbiased
estimate.

- **The set:** 24 examples, labelled by hand against recorded sources from the five test ideas.
  - 11 positives: direct statements, legitimate paraphrases and vendor-reported capabilities attributed to the vendor.
  - 13 negatives: changed numbers, partial support with an added detail, unsupported extra details, negation, contradiction, and
    vendor claims restated as independently proven.

| Validator | Positives accepted | Negatives rejected | False accepts | False rejects |
|---|---|---|---|---|
| Committed before Phase D (b4fac3c) | 8 / 11 | 12 / 13 | 1 | 3 |
| Phase D | 11 / 11 | 13 / 13 | 0 | 0 |

These figures were re-measured here, not copied from Codex's notes.

- **The false accept:** "Increase food waste with automated forecasting" against a page that says "reduce food waste".
- **The false rejects:** three legitimate paraphrases of repository and paper descriptions.

Citation safeguards are not weakened:
- quotations are still checked against the source text;
- unsupported details still make an item "uncertain";
- vendor statements are still attributed.

## Competitor precision and leads

The Phase C reviewed identity subset still applies: precision 7/15 → 7/7 and recall 7/7 within those controls. That is a selected
regression set, not an estimate of discovery recall.

Phase D reviewed the products that Phase C removes. On the Concept Desk recording, five products named on directory or article pages
are kept as unconfirmed leads, with their source IDs (S17, S21): Preuve AI, DimeADozen, ValidatorAI, IdeaBuddy and Rocket. They
stay out of the confirmed list. On the food waste recording, three web-found code repositories are listed as implementation
references, not products.

The two live benchmark reports predate the lead notes, so neither contains them.

## Live benchmark results (Codex's runs, 13 Dec 2026, about 11:56 UTC)

Both runs used the Phase D code before the Semantic Scholar change, so Semantic Scholar was still searched. It returned HTTP 429 in
both runs, which is why both reports are marked partial ("search provider coverage"). With the new default, that query would not
be made.

- **Full reports and PDFs (private, not in git):** `private/benchmarks/phase_d_20261213/`.
- **Committed:** only the metrics below.

| | Campus food waste | GCACE |
|---|---|---|
| Category / potential lens | AI/ML, commercial | research, research potential |
| Candidate sources interpreted by the model | 48 / 48 | 51 / 51 |
| Sources kept | 35 | 37 |
| Confirmed products | 4 | 0 (a research method; no product does the same job) |
| Papers (direct) | 8 (4) | 8 (0) |
| Repositories | 8 | 8 |
| Sections written by the model | 5 / 5 | 5 / 5 |
| Evidence items, quotations found in the source | 14, 12 | 18, 17 |
| Evidence support: excerpt / paraphrase / uncertain | 0 / 4 / 10 | 4 / 5 / 9 |
| Recommendations, all passing the generic-advice check | 11 | 10 |
| Fields repaired by the repair call | 5 (MVP and roadmap) | 0 |
| Tokens (Gemini / Groq / OpenRouter) | 24,573 (12,878 / 4,590 / 7,105) | 24,982 (13,104 / 0 / 11,878) |
| Time spent waiting on model calls | 27.7 s | 37.1 s |
| Models | Understand and interpret: Gemini flash-lite. Writing: OpenRouter free model, after Gemini's daily quota ran out. Repair: Groq. | Understand and interpret: Gemini flash-lite. Writing: OpenRouter free model; Gemini was skipped because its daily quota was used up. |

Notes on the table:
- **End-to-end runtime** was not recorded by these runs. The reports were finished about 57 s and 52 s after their retrieval
  timestamps.
- **Academic search:** OpenAlex returned 11 and 10 results.
- **"Uncertain" evidence** is high in both reports. The checker abstains on compound paraphrases and abbreviated excerpts, as
  documented in Phase C, and the report tells the reader so.

## Do recommendations need rule sets per idea type?

**Decision: not needed for these two categories.** This is judged from the two benchmark reports.

| What was checked | Campus food waste (commercial) | GCACE (research) |
|---|---|---|
| Category guidance used | Commercial lens | Research lens |
| What the recommendations covered | <ul><li>A head-to-head pilot against manual estimation and a simple attendance-and-menu forecast;</li><li>measuring forecast error, cooked quantity, waste and shortages;</li><li>checking with the pilot operator that the data is available;</li><li>asking operators what current waste costs them;</li><li>testing willingness to pay only after a measured improvement.</li></ul> | <ul><li>A controlled benchmark against the cited monitoring baselines;</li><li>an ablation of each proposed component;</li><li>pre-registering the primary outcome;</li><li>simulating the statistical guarantee before collecting human data;</li><li>reporting results by the factors a cited study names.</li></ul> |
| Passed the generic-advice check | 11 of 11 | 10 of 10 |
| Labelled as proposed, not done | Yes | Yes |

- **Gaps:**
  - Two of the 21 recommendations are cautions about how to make claims rather than experiments. For example: "do not claim a feature
    is missing from a competitor based only on a short excerpt".
  - No success thresholds are given. This is by design: the prompt forbids inventing them.
- **Not observed:** hardware, consumer-product and service ideas. A rule set per type should be reconsidered only if reports in those
  categories turn out generic.
- **Privacy:** GCACE's recommendations are summarised here, not quoted, because the submission may be unpublished.

## Tests and build (13 Dec 2026, Phase D working tree)

- Backend: `.venv/Scripts/python -m pytest -q -p no:cacheprovider` gives **776 passed** (1 warning). This includes 23 Phase D and
  Semantic Scholar tests.
- Frontend: `npx vitest run` gives **28 passed**, and `npx tsc -b` is clean.
- Production build: `npm run build` succeeded (371 KB JavaScript, 115 KB gzipped).

## Remaining limitations

- The claim checker uses rules, not entailment. Its calibration figures are in-sample (see above).
- The leads review covers the recorded fixtures and two live runs, not a measured recall.
- Recommendations were judged on two categories only.
- Both live benchmarks were partial because Semantic Scholar was still on, and the writing step ran on the OpenRouter fallback.
  Latency under normal Gemini conditions is still unmeasured (see `docs/quality/LIVE_COMPARISON_20261213.md`).
- **Privacy, earlier commits:** some local commits made before this phase include full test-idea submissions and reports. These
  commits were never pushed.
  - Files: `docs/quality/runs_20261213.json.gz`, `docs/quality/runs_after_20261213.json.gz` and
    `backend/tests/fixtures/*.json.gz`.
  - Before anything is pushed, the owner should decide whether those, GCACE especially, must be removed from history or replaced
    with sanitised versions.
- No intermediate evidence persistence, no new providers, no scores and no UI redesign, as required.

## Deploy readiness (13 Dec 2026, checked offline)

Not ready to deploy yet. Items marked **owner** need Hamsika's accounts or approval. Items marked **us** are the next engineering steps.

| Item | Status | Detail |
|---|---|---|
| API key rotation | Open: owner | Rotate every provider key before launch. Keys stay in host secrets and never go in git. |
| Gemini and Groq without billing | Open: owner | Use accounts with billing disabled so a used-up quota is an error, never a charge. OpenRouter is limited to `:free` models by code (`LLM_FREE_MODELS_ONLY=true`). |
| Supabase migrations | Open: owner | Apply `0001`–`0004` (`supabase/migrations/`). No migration has been added since 0004. Checked against the models: every table and column is covered, because sections, quality and statistics live in the report JSON and the usage table. |
| Render backend | Open: owner | <ul><li>Create the service.</li><li>Set `CORS_ORIGINS` to the Vercel domain, `ADMIN_TOKEN` (24+ characters), the keys and `DATABASE_URL`.</li><li>Keep `SEMANTIC_SCHOLAR_ENABLED=false`, the default in `render.yaml`.</li><li>Check memory and OCR on Render itself. Measured locally on Windows: 128 MB server + 94 MB OCR worker with two reports, one upload and one export at once. Not measured on Render.</li><li>Accept or work around the cold start after idle.</li></ul> |
| Vercel frontend | Open: owner | `frontend/vercel.json` points `/api` at `https://concept-desk-api.onrender.com`. Confirm that this matches the real Render URL, or change it. |
| Branch integration | Open: owner decision, then us | `stability` is 31 commits ahead of `main` and has not been merged. After approval: merge, then re-run the backend and frontend suites, the build and the browser end-to-end test on the merged branch. |
| Live speed | Open: us, needs the owner's go-ahead for quota | Last live runs took 66–130 s, against the 30–60 s target, during Gemini errors and quota exhaustion. Not yet re-measured on a normal provider day (about 110k tokens for five ideas). |
| Slide-deck PDFs | Done: commit 932049e on `stability` | Presentation PDFs are detected (landscape pages, short title-led slides) and read slide by slide in order. Diagrams, charts and tables are named as such. Agenda, closing or thank-you slides, title-slide team lines and branding are left out of the idea fields. The AI draft is told it is reading a deck. Covered by 6 tests in `tests/test_slide_decks.py`, including a scanned deck. Not yet on `main`. |
| Daily capacity | Known limit: owner to review | <ul><li>Estimate: about 10–14 reports a day at `LIMIT_LLM_TOKENS_PER_DAY=250000`, using 18–26k tokens per report.</li><li>The 5M monthly budget allows about 7–9 a day on average.</li><li>Real provider free quotas may be lower: Gemini's daily quota ran out during testing today.</li></ul> |
| Storage | Known limit: owner to watch | Estimate: about 400 MB with 180-day retention, against Supabase's free 500 MB (reports are 107–145 KB of JSON each). Shorten the retention or upgrade if usage approaches the limit. |
| Private data in git history | Open: owner decision | Full test submissions and reports are in earlier local commits (see Remaining limitations). Decide before any push. |

## Commit status

Phase D is committed as one commit on the local `stability` branch. Nothing was pushed, merged or deployed.
