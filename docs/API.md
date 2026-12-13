# API

Base URL: `http://localhost:8000` locally. Interactive OpenAPI docs: `/docs` and `/openapi.json`.

Analysis endpoints belong to an anonymous **session**: the API sets an `HttpOnly`, `SameSite=Lax` cookie
(`__Host-cd_session` in production, `cd_session` in development) holding a random token, on the first request that needs one,
and renews it on every request. Only the token's SHA-256 hash is stored. Requests only see their own desk; a missing or malformed
cookie simply starts a new, empty desk. Browsers must send requests with credentials (`fetch(..., { credentials: 'include' })`).

`POST`, `PATCH` and `DELETE` requests whose `Origin` (or `Referer`) is not in `CORS_ORIGINS`, or that a browser marks
`Sec-Fetch-Site: cross-site`, are refused with `403`. Every `/api` answer carries `Content-Security-Policy: default-src 'none'`.

| Method | Path | Description |
|---|---|---|
| POST | `/api/session` | Start or renew this browser's session → `{ "migrated": 0, "retention_days": 180 }`. In development only, an `X-Desk-Id` header naming an old browser-made desk id moves that desk to the cookie, once |
| DELETE | `/api/desk` | Delete every idea and report of this session, stop its running research, forget its saved model answers and clear the cookie → `{ "ideas": n, "analyses": n }` |
| GET | `/api/health` | Status and which integrations are configured (`capabilities[]`; `llm_providers[]` lists each language model provider) |
| POST | `/api/analyses` | Submit an idea (`IdeaIn`, plus optional `force_refresh`). If this desk already has the same idea queued or running, that analysis is returned instead. Returns `202` + `AnalysisOut` (status `queued`). Rate limited per desk (default 6/hour) and per network (five times that, not used behind the Vercel forward → `429` with `Retry-After`) |
| GET | `/api/analyses?q=&bookmarked=&limit=` | List `AnalysisSummary[]`, newest first; `q` searches title and description |
| GET | `/api/analyses/{id}` | `AnalysisOut` with `progress[]`, `error`, and `report` when completed |
| POST | `/api/analyses/{id}/rerun` | Re-research the same idea as a new analysis (`202`), or return the one already running. Optional body `{ "force_refresh": true }` |
| DELETE | `/api/analyses/{id}` | Delete an analysis (and its idea if no analyses remain), stopping it if it is still running → `204` |
| PATCH | `/api/ideas/{idea_id}/bookmark` | Body `{ "bookmarked": true }` → latest `AnalysisSummary` |
| GET | `/api/analyses/{id}/pdf` | Branded PDF (`409` until completed) |
| GET | `/api/demo/report` | The DEMO DATA report (`is_demo: true`, `mode: "demo"`) |
| GET | `/api/demo/report/pdf` | Demo PDF, watermarked DEMO DATA |

## `IdeaIn`

```json
{
  "title": "3-120 chars (required)",
  "description": "20-2000 chars (required)",
  "problem": "≤1000, optional",
  "audience": "≤500, optional",
  "solution": "≤1000, optional",
  "category": "software | ai_ml | saas | research | hardware | social_impact | consumer | other",
  "tech_preferences": "≤300, optional",
  "pdf_notes": "≤3000, optional: notes from the submitter's PDF, reviewed by them"
}
```

`"force_refresh": true` (default `false`) ignores saved search results and model answers; the
new ones are still saved.

Validation errors return `422` with FastAPI's `detail[]`.

## `AnalysisOut`

`id, idea_id, title, category, status (queued|running|completed|failed), stage, mode
(live|evidence_only), bookmarked, created_at, completed_at, headline, idea, progress[]
{stage, status, message, at}, error, report`.

Progress stages in order: `understand, search, verify, interpret, assess, synthesise, validate`.

## `Report` (abridged)

```text
mode, methodology (missing or different from today's = an older report, marked as such), is_demo, llm_used, generated_at, idea, profile (IdeaProfile incl. search_queries)
executive_summary: Claim[]           problem_audience: Claim[]
competitors: Competitor[]            comparison: { features[], rows[{competitor, source_id, cells}], method }
open_source: Repo[]                  research: Paper[]
novelty: { statement: Claim, closest_source_ids[] }
feasibility: { complexity, factors[], external_apis[], data_dependencies[], bottlenecks[], security[], effort_estimate: Claim, building_blocks[] }
stack[], gaps: Claim[], differentiation: [{ title, rationale: Claim }], mvp, roadmap[], risks[], final_assessment: Claim[]
scores: [{ key, name, value|null, band, criteria[], method, inputs, explanation, source_ids[], confidence, disclaimer }]
sources: Source[]                    limitations: { retrieved_at, providers[], searches[], notes[] }
validation: [{ severity, message, claim }]
generation?: { prompt_version, calls[{task, provider, model, outcome, reason, *_tokens, latency_ms}], *_tokens, cache_hits }   technical metadata, null on older reports
```

`Claim = { text, label: VERIFIED|INFERRED|UNVERIFIED|NOT_FOUND, source_ids: ["S1"], note? }`

`Source = { id, type: web|github|paper, provider, title, url, retrieved_at, query, metadata,
verification: verified|reachable|unreachable|unchecked|failed, verification_note, excerpt, relevance }`

The complete typed contract is `backend/app/schemas.py` (Python) and
`frontend/src/lib/types.ts` (TypeScript).

## PDF uploads

See [PDF_UPLOADS.md](PDF_UPLOADS.md) for the whole flow.

- `GET /api/uploads/info`: limits, whether OCR is available, the AI providers that would receive
  text or pictures with their data-use terms, the consent version, and what is kept.
- `POST /api/uploads/pdf`: the PDF as the body, `Content-Type: application/pdf`, `X-Filename:
  <url-encoded name>.pdf`. Returns pages, visuals (status, reason, OCR text, preview), a local
  draft, limitations and a one-time `ticket`. Errors: `415` not a PDF, `413` over 10 MB or 30
  pages, `422` encrypted, damaged or empty, `429` daily limit or an upload already running, `503`
  every worker busy.
- `POST /api/uploads/draft`: `{ticket, consent: true, consent_version, pages: [{page, text}],
  visuals: [{id, page, kind, ocr_text, preview}], include_visuals: [ids]}`, exactly as returned by
  the upload. Returns the AI draft with page references and flags, and the sent visuals' readings.
  Errors: `400` no consent or content that does not match the upload, `404` ticket expired, used
  or another browser's, `429` today's PDF token budget used, `502` every model failed (the local
  draft stays), `503` no model configured.
