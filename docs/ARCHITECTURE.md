# Architecture

## Reading a qualitative report

The optional `quality` field records candidate source IDs before interpretation filtering,
the subset with explicit model decisions, successful request groups and missing or repaired
sections. Historical reports have unknown coverage. A candidate can be rejected after
classification, so coverage and final bibliography size differ. A URL check establishes
accessibility, a bibliographic match establishes publication identity and a quotation match
establishes text attribution. None alone establishes that the conclusion follows.

The report distinguishes full AI coverage, partial coverage, degraded interpretation and
evidence-only writing. These describe processing, not the truth or novelty of the submission.
One targeted repair may supply missing fields. Existing valid fields are never replaced by
that repair. Unresolved omissions remain visible. New qualitative reports use the written
feasibility assessment and its individual constraints without a separate overall difficulty
rating. Saved reports retain their original rating.

## Overview

The router tries configured fast models for interpretation, then distinct configured
strong models when enabled. OpenRouter routes must end in `:free`. Gemini and Groq
accounts must have billing disabled by the operator. The server cannot inspect billing.
The model catalogue in `app/llm/budgets.py` has separate context, completion and
rolling per-minute allowances. `LLM_CAPABILITIES` overrides individual fields by
`provider:model`; verify account quotas before changing them. The optional legacy
`LLM_REQUEST_TOKEN_LIMITS` adds a per-request ceiling. Estimates use schema
format, prompt size, per-model character ratios and an image allowance, not an exact
tokenizer. Minute reservations are process-local. Other workers and outside traffic
can still trigger upstream limits.

The first interpretation uses one multi-source request when feasible. Only omissions
or failed groups get smaller web, paper or repository schemas, up to
`LLM_MAX_EVIDENCE_BATCHES` additional groups. They share the submission, contribution IDs
and source index. Each group can classify only its own IDs. The combined decisions
flow through the same global checks and comparison logic. Interpretation reserves
up to one synthesis timeout within the existing run budget. Expired budgets and
failed groups reduce reported coverage instead of inventing decisions.

```
Browser (React SPA)                         FastAPI service                               External sources
──────────────────                          ───────────────                               ────────────────
/new  ── POST /api/analyses ──────────────▶ create Idea + Analysis (queued)
                                            start background task ─┐
/analysis/:id ── GET (poll 1.2s) ─────────▶ progress[] / report    │
                                                                   ▼
                                            ResearchPipeline.run(idea)
                                              1 understand ─────────────────────────────▶ Language model (optional)
                                              2 search (parallel per provider) ─────────▶ Tavily · GitHub · OpenAlex · optional Semantic Scholar
                                                 └─ every result → EvidenceRegistry (S1, S2…)
                                              3 verify web URLs (HEAD/GET) ─────────────▶ source sites
                                              4 interpret (competitors, paper roles) ───▶ Language model (optional)
                                              5 assess (feature matrix, rules, scores)
                                              6 synthesise (cites source ids) ──────────▶ Language model (optional)
                                              7 validate every claim against registry
                                            persist report JSON + sources + search_log
/analysis/:id/pdf ─────────────────────────▶ ReportLab PDF
```

## Backend modules (`backend/app`)

| Module | Responsibility |
|---|---|
| `config.py` | Typed settings from env vars (pydantic-settings) |
| `schemas.py` | API contracts and the `Report` model (mirrored in `frontend/src/lib/types.ts`) |
| `db.py` | SQLAlchemy 2 models: `ideas`, `analyses`, `sources` (evidence registry), `search_log`, `llm_cache`, `search_cache`, `usage` |
| `http.py` | Shared HTTP layer: timeouts, bounded retries with jittered backoff on 429/5xx and transport errors, safe error messages |
| `research/adapters/` | One adapter per source: `tavily`, `github`, `openalex`, `semantic_scholar`, plus `url_check` |
| `research/evidence.py` | `EvidenceRegistry` and the claim validator |
| `research/understanding.py` | Stage 1: LLM profile, or keyword-heuristic profile |
| `research/pipeline.py` | Orchestration of stages 1-7, evidence-only templates |
| `research/feasibility.py` | Rule-based complexity signals and stack suggestions |
| `research/scoring.py` | Five-level scores and confidence |
| `research/claims.py` | What may be concluded from what was and was not found |
| `research/pages.py` | Reads full pages to check claims |
| `research/ideatype.py` | Kinds of idea and the advice for each |
| `limits.py` | Daily public limits |
| `llm/client.py`, `llm/prompts.py` | Language model interface, separate prompts per stage, `PROMPT_VERSION` |
| `llm/providers.py` | Gemini, Groq and OpenRouter over REST; error classification |
| `llm/router.py` | Fallback order, retries, time budget, quota memory, usage log |
| `cache.py` | Saved model answers and searches; sharing of identical live requests |
| `report/pdf.py` | Branded PDF export |
| `routers/analyses.py` | REST endpoints, background runs, rate limiting, desk scoping |
| `routers/uploads.py` | PDF upload and the consent-gated AI draft ([PDF_UPLOADS.md](PDF_UPLOADS.md)) |
| `uploads/` | PDF reading page by page (`extract.py`), local OCR (`ocr.py`), the worker process with its time limit (`worker.py`), form drafts (`draft.py`) |

## Anti-hallucination design

1. **Source-first.** Nothing is written until searches finish. The LLM sees only retrieved
   sources, identified by id, and is told to cite ids, never write URLs, never state numbers
   that are not in a source, and never call an idea original.
2. **Evidence registry.** Each result becomes a `Source` with id, type, provider, URL,
   retrieval timestamp, metadata, verification status and excerpt. Duplicates merge; a paper
   returned by both OpenAlex and the opt-in Semantic Scholar adapter is marked *cross-verified*.
   Results with no URL or title, or below a relevance threshold, never enter the registry.
   Relevance ignores generic vocabulary (web, technology, project, analysis, AI…). Papers face a
   stricter bar: relevance ≥ 0.30 (≥ 0.20 when the title alone has 3 idea terms), at least 3
   matching core terms, at least 1 in the title, and any paper the LLM judges to be about a
   different subject is dropped. A paper is matched against the idea's terms plus the terms of
   the academic query that found it. The count of papers left out is reported in the limitations.
   A run that keeps no sources at all is marked *failed* with the per-source reasons; it is
   never shown as a completed report.
3. **Claim validator** (`EvidenceRegistry.validate_claim`), applied to every claim in the report:
   - links that are not registered sources are removed;
   - citations to unknown ids are dropped and flagged;
   - `VERIFIED` without a usable citation becomes `UNVERIFIED`;
   - `VERIFIED` whose cited text shares < 25% of the claim's key terms becomes `UNVERIFIED`;
     25-50% becomes `INFERRED` (reachable ≠ supportive);
   - claims citing only unreachable sources become `UNVERIFIED`;
   - any statistic (%, currency, millions…) not present in the cited text makes the claim
     `UNVERIFIED` and raises an error flag;
   - `NOT_FOUND` never carries citations;
   - claims that something is *absent* ("lack", "not offered", "none of…") are capped at
     `INFERRED`, hedged with "(based on the pages retrieved)" and annotated that the products
     may still offer it, because short excerpts cannot prove a feature is missing;
   - claims describing the submitted idea itself are labelled `INFERRED` ("comes from your
     submission"), never `VERIFIED` by external sources.
4. **Competitor grounding.** An LLM-proposed competitor is dropped unless its source id
   exists, is a web source, and the competitor's name literally appears in that source's text.
5. **Failures are disclosed, never filled.** Each query is logged (`ok`/`failed`/`skipped`).
   Missing credentials mark a provider unavailable. The report's limitations list every gap.
   Scores that depend on a source that returned nothing are withheld (`insufficient`) rather
   than computed from zeros.
6. **Validation flags** produced during a run are stored with the report and shown under
   *Search coverage → Evidence checks that changed this report*.

Covered by `backend/tests/test_hallucination.py` (fake competitors, fabricated papers,
invalid GitHub URLs, unsupported statistics, missing metadata, broken links).

## Language model fallback

For each step the router goes through `LLM_PROVIDER_ORDER`: saved answer, else skip if resting,
else call.

| What happens | What the router does |
|---|---|
| Temporary 429 | Wait (the provider's own time, else exponential backoff; 10 s at most), up to 2 retries, then next |
| Quota used up (daily, or a wait over 60 s) | No retry. That model rests until midnight Pacific (Gemini daily), the stated time, or an hour |
| 401/403, invalid key | Provider off until restart (403 from OpenRouter means one refused request, so it only moves on) |
| 5xx, timeout, network | One retry, then next |
| Too large, refused, unknown model | Next |
| Invalid JSON or wrong structure | One repair request, then next |
| Every provider failed, or 240 s of model time used | Evidence-only templates |

Gemini quota is tracked per model, so a used-up fast model does not switch off the strong one.
Every answer must fit the same Pydantic model and pass the same claim validator, whoever wrote it.
The whole report stops after `REPORT_MAX_SECONDS` (420) and is marked failed.

The model cache key is a SHA-256 of provider, model, prompt version, output schema, normalised
prompt (which holds the idea) and the ids, URLs and excerpts of the evidence. The search key is provider, adapter
version, normalised query and limit. Failed and empty searches are not saved. Sharing identical
live requests and quota memory are per process, like the rate limiter.

Model ids were checked on 11 December 2026 against Gemini's live model list,
console.groq.com/docs/models and openrouter.ai/api/v1/models.

Logs record provider, model, task, prompt version, cache hit or miss, tokens, time and outcome, and
never ideas, prompts, answers, search queries or keys.

## What a report may conclude

**Not finding something is never evidence.** `research/claims.py` and `research/evidence.py`:

| Kind of statement | Text starts with | Label | Needs |
|---|---|---|---|
| Documented gap | `Documented need:` | `VERIFIED` | Words quoted exactly from an **independent** source, about this idea's subject, that say something is hard, missing, costly or unknown. Code checks all of it |
| Possible differentiation | `Potential opportunity:` | `INFERRED` | A cited source, and no reliance on something being absent. A need quoted from a seller, or from a page that can't be confirmed as independent, ends up here |
| Guess | `Unverified hypothesis:` | `UNVERIFIED` | Nothing, but it says how to test it |

- **Dates, figures and names** (`research/facts.py`). Every year, count, percentage and sum in a `VERIFIED` claim must be in its
  source, or it becomes `UNVERIFIED`. A name, or a strong word ("confirms", "most", "always"), that isn't in the source makes it
  `INFERRED`. So does a figure that only appears in an unrelated part of the page.
- **Who is speaking** (`research/provenance.py`). Papers, government, universities, news, discussion and review sites are independent.
  Product sites, shops, press releases, paid market reports and "best of" lists are not. Anything else is unclear, and does not
  document a need.
- A model's `VERIFIED` claim without an exact quote becomes `INFERRED`.
- A claim that nobody does something is removed if a retrieved source shows otherwise. The check matches words,
  so it misses contradictions in other wording.
- Absence claims that remain are hedged and never `VERIFIED`.

**Full pages** (`research/pages.py`). Up to 8 competitor and need pages, plus up to 4 behind other `VERIFIED` claims, are
read in full: public addresses only, robots.txt respected, 1.5 MB and 10 seconds at most, saved for a day. Each source's note says whether the full page or only the
excerpt was checked.

**Competitors.** Products named in articles and shops are kept, and up to three extra searches look for their own sites.
If none is found the text says so. Kinds: direct, indirect, and adjacent (stored as `alternative`). Papers and
repositories (implementation references) have their own sections.

**Repositories** are kept when the language model says which function of the idea the code performs. Written rules
(`research/repofit.py`, no model calls) then require the repository's own description to cover one of the idea's functions, and
leave out games, crypto, exercises, link lists, templates, copies, archived and abandoned code. An idea about one of those things
keeps it.

**Idea types** (`research/ideatype.py`): software, hardware, research, consumer product, service. The type decides how searches are
planned and what the advice covers.

**Duplicates.** Pages sharing most of their text, and a paper's own web page, count as one source.

## Scoring

Five levels: 10, 30, 50, 70, 90. These are judgements from written rules, **not validated measurements**. A score is withheld when the
evidence cannot justify it. The exact rule, inputs and sources are stored with each score (`research/scoring.py`).

| Score | 10 | 30 | 50 | 70 | 90 | Withheld when |
|---|---|---|---|---|---|---|
| Similarity | Adjacent products only | Indirect competitors | 1-2 direct | 3+ direct, or 1 close | 3+ close | No web search, or nothing comparable found |
| Differentiation | 3+ close competitors | Any direct or close competitor | Indirect only | Never | Never | No comparable product or paper; or above 30 when under ¾ of the searches worked |
| Feasibility (difficulties) | 4+ high | 2-3 high | 1 high or 3 moderate | Fewer | Software, at most 1 moderate, 2+ similar projects | Non-software and none recognised |
| Research | 1-2 background papers | 3+ background | 1-2 direct | 3-4 direct | 5+ direct | No papers found |
| Potential (key `opportunity`) | | Cap: feasibility under 50, or the submitter's own figures leave nothing per sale | 1 independent source states the need (study: 1 paper states the problem is unresolved) | 2+ independent sources (study: papers from 2+ author groups, and 3+ related papers kept) | Never | No independent source states the need (study: no paper states it is unresolved), or feasibility not scored |

*Close* means the competitor's own page shows at least half of the key features, whatever label the model gave it. For research
ideas, similarity and differentiation compare with papers instead of products.

**Each piece of evidence is counted once.**

| Score | Built from | Not built from |
|---|---|---|
| Similarity | How many competitors (or papers) do the same thing, and how close they are | Needs, feasibility |
| Differentiation | The same competitor closeness, read the other way round | Needs (counted under potential only) |
| Feasibility | Difficulties recognised in the idea, similar open-source projects | Competitors, needs |
| Research | Papers kept, direct vs background | Needs |
| Potential, commercial | Needs quoted from retrieved, independent sources (one per site or author); technical feasibility; unit economics from the submitter's own figures | Differentiation, similarity, a need written only in the submission, a need quoted from a page selling a solution |
| Potential, research | Papers stating the problem is unresolved (significance shown by a body of related work); methodological feasibility | Web demand, differentiation |

Similarity and differentiation still share their input (they are two readings of competitor closeness); potential is independent of both,
so a crowded market with proven demand can have high similarity and high potential.

**Confidence** is the weighted mean of seven parts, each 0 to 1:

| Part | Weight | Meaning |
|---|---|---|
| Components | 0.25 | Share of the idea's named parts (methods, features) the score's sources cover |
| Quality | 0.20 | Full page read 1.0; paper 0.9 (1.0 in two indexes); repository 0.8; page opened 0.6; not opened 0.4; unreachable 0.1 |
| Independence | 0.15 | Different sites, authors or owners; full marks at four |
| Relevance | 0.15 | Match with the idea; full marks at 0.6 |
| Consistency | 0.10 | Share of the evidence pointing the same way |
| Full text | 0.10 | Share of sources read in full, not just an excerpt or abstract |
| Searches | 0.05 | Share of planned searches that worked |

High from 0.75, medium from 0.5; at most medium with fewer than three independent sources or under half the components covered, low
with one source or under a quarter covered. One level lower if any search behind the score failed, low if fewer than half worked.
Feasibility is medium at most. Potential is never more confident than feasibility.

**Methodology version.** `METHODOLOGY` in `schemas.py` is saved with each report and is part of every saved model answer's key.
Change it whenever these rules change: older reports then open with a notice asking for a new run, and older model answers are not
reused. `report/notices.py` also marks evidence-only and half-finished analyses.

## Public limits

`limits.py`, on unless `APP_ENV` is `development` or `test` (or `PUBLIC_LIMITS` says otherwise). Counted in the `usage` table, so a restart does not reset them.

| Limit per day (UTC) | Default | Setting |
|---|---|---|
| Reports per browser | 3 | `LIMIT_REPORTS_PER_DESK_PER_DAY` |
| Reports per internet address (shared Wi-Fi counts as one) | 15 | `LIMIT_REPORTS_PER_IP_PER_DAY` |
| Reports for everyone | 20 | `LIMIT_REPORTS_TOTAL_PER_DAY` |
| Model tokens, then evidence-only reports | 250,000 | `LIMIT_LLM_TOKENS_PER_DAY` |
| PDF uploads per browser / network / everyone | 3 / 10 / 20 | `LIMIT_UPLOADS_*` ([PDF_UPLOADS.md](PDF_UPLOADS.md#limits-and-safety)) |
| Model tokens for AI drafts from PDFs | 100,000 | `LIMIT_PDF_TOKENS_PER_DAY` |

One report at a time per browser. How each way round is closed:

| Attempt | What happens |
|---|---|
| New browser cookies | The network limit (hourly and daily) and the overall limit still count them; behind the Vercel forward only the overall limit |
| Many requests at once | Each place is taken by one database statement, so the last one cannot be taken twice |
| Forged `X-Forwarded-For` | Ignored, or only the entry our own proxy added is read (`TRUSTED_PROXY_HOPS`) |
| Changing networks (phones, VPNs) | Not preventable without accounts; the overall limit is the backstop |

The model-token limit is checked when a report starts, so reports already running can go a little over it.
Hosting settings this depends on are in [DEPLOYMENT.md](DEPLOYMENT.md#limits-and-proxies).

## Key decisions

| Decision | Why |
|---|---|
| In-process background tasks + polling | No extra infrastructure for an MVP. Runs interrupted by a restart are marked failed on boot. A queue (e.g. RQ/Celery or Supabase Edge Functions) is the upgrade path. |
| Anonymous **session cookie** instead of auth | Private history without accounts. A random token in an `HttpOnly`, `SameSite=Lax` cookie (only its hash is stored), with an origin check on every change and 180-day deletion. It is not an account: whoever copies the cookie can read that desk. Supabase Auth is the next step. |
| SQLAlchemy + SQL migration file, no Alembic | Same models run on SQLite and Postgres; the canonical schema is `supabase/migrations/0001_init.sql`. |
| Language models via REST (no SDKs) | One small dependency surface; model names configurable because they change. |
| Evidence-only mode without an LLM | Keeps the product useful and honest with zero paid keys. |
| ReportLab for PDF | Pure Python, no system libraries on Render; fonts are bundled (OFL). |
| Tailwind v4 tokens in `index.css` | One source for the palette, type and component classes. |
| In-memory rate limiter | Fine for one instance; move to Redis/Postgres when scaling out. |

## Design system (`frontend/src/index.css`)

- **Colour tokens**: `ivory`, `paper`, `cream` grounds; primary `oxblood`, `clay`, `powder`,
  `sage`, `moss`; supporting `chalk`, `sand`, `olive`, `plum`, `taupe`; `bark` for long text.
- **Type**: Cormorant Garamond (display), DM Sans (UI/body), Caveat (annotations), self-hosted
  via Fontsource.
- **Components**: `btn-primary`, `btn-rose`, `btn-secondary`, `btn-ghost`, `card`, `card-sand`,
  `card-chalk`, `field`, `field-ruled`, `field-label`, `eyebrow`, `hand`, `link`; evidence
  badges, citation chips with source popovers, confidence dots, score bars, vine divider,
  botanical SVGs (`components/Botanicals.tsx`), empty/error states.
- **Motion**: sprouting hero illustration, notebook page-in, staged report fades; all disabled
  under `prefers-reduced-motion`.
- **Accessibility**: semantic landmarks, skip link, visible focus rings, labelled form fields with
  linked hints/errors, table captions, `aria-pressed` toggles, text alternatives for charts.
