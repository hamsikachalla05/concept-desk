# Beta plan: qualitative analysis, stability, presentation PDFs

Status: proposal, 13 Dec 2026. Nothing here is implemented yet. It waits for approval. Scope is frozen: no new
features, no scoring work, no new research or evaluation phase.

## 1. Branches and status

| Branch | Holds | State |
|---|---|---|
| `main` | Redesigned site and pipeline before V2 | 7 commits ahead of `origin/main` (not pushed) |
| `eval-v2` | V2 evaluation (scored), plus `pdf-upload` and `research-fixes` merged in | 11 commits ahead of `main`. Head 90ac346. Tests: 662 backend, 24 frontend. |
| `archive/numerical-scoring` and tag `scoring-v2-final` | The scoring implementation, its experiments and docs, frozen at 90ac346 | Kept for reference; nothing deleted |
| `stability` | This audit (`docs/STABILITY_AUDIT.md`), the deck fixtures, this plan | Local |

**Integration:** I would do all beta work on `stability` (it already contains `eval-v2`), then fast-forward or merge
it into `main` locally once tests and end-to-end checks pass. `pdf-upload`, `research-fixes` and `ui-redesign` are
already contained, so there is nothing else to reconcile. Pushing and deploying happen only after you approve.

## 2. What is already done and reusable

- **Research pipeline:** search across web, GitHub, OpenAlex and Semantic Scholar; link checks; deduplication;
  relevance; the contribution decomposition (core contributions and supporting components); solution comparisons
  with whole-idea and per-contribution coverage; distributed overlap; research gaps; implementation advice;
  category-specific potential criteria; claim validation; caching; budgets; rate limits.
- **The V2 evaluation:**
  - its per-criterion *reasoning*, evidence lists, "against" evidence, the uncertainty states (insufficient evidence,
    provisional, withheld) and the cited-baseline rules carry over directly into qualitative text;
  - the numbers are what goes;
  - the distinction between proposed and demonstrated originality already exists: it is "if its claims hold" versus
    "evidence-supported".
- **LLM routing:** provider fallback (Gemini → Groq → OpenRouter), per-task timeouts, bounded 503 retries, the
  prompt and answer cache, token accounting.
- **PDF upload:** a worker process, OCR, the consent-gated vision draft, page references, editable review fields,
  limits, privacy.
- **Report UI and PDF:** sections, citations, evidence chips, the "made with an earlier method" notice for old reports.

## 3. Required changes

### A. Qualitative analysis instead of scores

- **Five sections:**
  - Originality;
  - Existing work and similarity;
  - Differentiation;
  - Technical feasibility;
  - Research, commercial or social potential, by category.
- **Each section has four parts:**
  - an *Assessment*: 2–4 sentences of specific reasoning;
  - *Evidence*: cited sources, each tagged *direct competitor*, *partial overlap*, *transferable research* or
    *background*;
  - *Limitations and uncertainty*: what was not found, and whether that is insufficient evidence or confirmed absence;
  - *Recommendations*: 1–3 concrete next steps.
- **Originality states the proposed contribution and the demonstrated contribution separately.** It makes no "novel"
  or "publishable" claim unless cited comparisons support it.
- **No labels:** no High/Medium/Low, stars, bars or other ordinal stand-ins anywhere, including the PDF.
- **Implementation:**
  - new schema fields `QualitativeSection` (assessment, evidence[{source_id, role, what_it_shows}], limitations[],
    recommendations[], evidence_state);
  - the scores and score UI are removed from the live path;
  - the scoring modules stay in the archive branch only.
- **Old reports:** saved reports that have scores open with the existing notice, reworded: "made with an earlier,
  score-based method; re-run for the current analysis". Their old scores are shown collapsed and marked historical,
  never as current.

### B. Research-quality fixes carried forward

1. **Source-id reuse bug** (`research/evidence.py:158`):
   - ids are `S{len(sources)+1}`, so after `drop()` a later `add()` reuses an existing id and overwrites that source
     (this is how Velnora's S21 title came to mismatch its content);
   - fix: a monotonic counter, refusal on collision, a drop-then-add regression test, and a competitor URL that must
     match its source's URL.
2. **The `_floor` rule** (`evaluation.py:167`) raises methodology and capability overlap whenever a source *names*
   components. Mentioning a technology is not shared method. Remove it.
3. **Shared components are not equivalent methods.** Keep the three-level consistency check from 90ac346 as the rule
   for the *wording* of overlap ("shares one supporting technique" is not "does the same thing").
4. **Source roles** (competitor / partial / transferable / background) are assigned in the interpret call. They are
   checked against the source's own text, and any claim must quote or cite that text.
5. **"Not found" is not "does not exist":** gaps say which searches ran and which failed.
6. **Kept as they are:** competitor discovery, papers, repositories, research gaps, implementation recommendations
   and category-specific analysis.

### C. Two LLM calls instead of three

- **Today, on a normal run:**

  | Call | Model | Tokens in / out | Time |
  |---|---|---|---|
  | understand | Gemini flash-lite | about 1.3k / 0.8k | 3 s |
  | interpret | Gemini flash-lite | about 6.7k / 1.3k | 4 s |
  | synthesise (scoring) | Gemini flash | about 5.3k / 4.6k | 20 s; 19–84 s when it falls back |

  Velnora's full run took 57 s and 17.9k tokens.
- **Proposal:** fold the five qualitative sections into the interpret call.
  - It already sees every source and produces the comparisons.
  - Its output grows to about 3.5–4k tokens; its input grows by about 1k for the section instructions.
  - It moves to the stronger flash model, because depth matters more than saving one cheap call.
- **Expected:**
  - about 11–12k tokens per report instead of about 18k (**−35 to −40%**);
  - one fewer round trip, so about 10–15 s less (**30–45 s per report** under normal provider conditions);
  - with one provider fallback, about 60–75 s instead of 128 s.
- **Safeguard:** an offline comparison on the five recorded ideas (GCACE, Velnora, PEAK, Concept Desk, food waste)
  checks citation accuracy and depth before switching. If the merged call loses quality, the qualitative sections
  stay a separate, smaller third call (about 3k out) and the scoring prompt goes away.
- **Groq:** its 8k request limit already rules it out for the large call. Fallback stays OpenRouter. Graceful
  degradation: if no model answers, the sections are written from evidence-only templates with an explicit note, as
  today.

### D. Stability (from the audit)

F1–F5 and F8 in `docs/STABILITY_AUDIT.md`:
- request timeouts, abort and retry;
- no polling leaks or stale overwrites;
- separate busy states for report actions;
- a cached, bounded, off-thread PDF export (no AI calls);
- a direct API connection in local development;
- event-loop hygiene.

### E. Presentation PDFs (a non-negotiable requirement)

F6–F7 in the audit:
- document-type detection (paper, document, presentation, scanned, mixed);
- slide mode: per-slide titles and bullet levels, with agenda, "thank you" and team slides recognised;
- branding and slide numbers stripped;
- problem, solution, method, audience and objectives gathered across slides, with slide references;
- vector charts and diagrams detected and flagged when not interpreted;
- at most 2–3 of them offered to the existing consent-gated vision call.

The title rule already passes on all eight fixtures. Regression tests use `tests/deck_factory.py`: a college
project deck, a pitch deck, a diagram-heavy deck and a scanned deck, plus the existing paper and mixed fixtures.

### F. UI and PDF report

- Score dashboards, bars and score cards are replaced by the five qualitative sections, in the existing visual style.
- The web report and the PDF use the same section model, so they stay consistent.
- No redesign.

## 4. Estimated time (focused work, offline tests first)

| Work | Estimate |
|---|---|
| B. research-quality fixes | 1.5 h |
| D. stability fixes and an end-to-end browser harness | 4–5 h |
| E. presentation PDFs | 4–5 h |
| C. merged interpret call and offline comparison | 3–4 h |
| A + F. qualitative schema, web report, PDF, old-report handling | 5–6 h |
| Integration, full regression, end-to-end runs, one or two controlled live runs, before/after numbers | 2–3 h |
| **Total** | **about 20–24 hours of work**, so 2.5–3 working days |

**Proposed order:** B, D, E (independent of the analysis format), then C, then A + F. Stability and PDF ingestion
land first and can be checked while the analysis changes are made.

## 5. Deployment blockers (beyond this plan)

1. **Rotate the API keys** that were pasted in chat (Gemini, Groq, OpenRouter, Tavily and any others) before any
   public deploy.
2. **Supabase migration `0004_pdf_notes.sql`** must be applied to the production database (`db.py:182`).
3. **`vercel.json`:** the rewrite points at `https://concept-desk-api.onrender.com`. Confirm that is the real Render
   service URL.
4. **`CORS_ORIGINS` on Render** must list the Vercel domain(s).
5. **OCR on Render:**
   - benchmark the Docker image with Tesseract on the 512 MB instance (`scripts/bench_pdf.py`);
   - the API process idles at about 105 MB locally, and PDF workers are separate processes;
   - confirm peak memory with simultaneous PDF reading and report generation.
6. **Render free instances sleep:** the first request after idle takes 30–60 s. Fix F1's timeouts and retry must
   show a "waking the server" state rather than an error.
7. **Remove score wording from user-facing text:** the landing page, help text, the report and the PDF must no longer mention scores.

## 6. Before and after measurements I will report

- Report generation time and tokens per call, on 2–3 ideas.
- Report open time, the stuck-open rate (currently 3 of 27 locally), long tasks and heap.
- Export time: first export and cached repeat.
- API latency with 8 simultaneous exports (currently report GET 2.8 s, list 3.7 s).
- PDF extraction field accuracy on the eight fixtures.
