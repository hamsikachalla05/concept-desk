# Feature checklist

Legend: ✅ fully implemented and tested here · 🟡 implemented, partially verified · 🔑 needs credentials to work · ☁️ needs external deployment setup

## Definition of done (brief §14)

| # | Requirement | Status |
|---|---|---|
| 1 | Open Concept Desk | ✅ |
| 2 | Submit an actual idea | ✅ |
| 3 | Trigger a real research workflow | ✅ seven-stage pipeline runs per submission |
| 4 | Retrieve information from external sources | ✅ web, GitHub and OpenAlex by default, with an optional second academic index |
| 5 | Discover existing competitors | 🔑 needs `TAVILY_API_KEY` |
| 6 | Discover relevant research papers | ✅ OpenAlex by default, Semantic Scholar only when enabled with a key |
| 7 | Discover relevant GitHub repositories | ✅ GitHub REST, no key needed |
| 8 | Receive a structured analysis | ✅ 16 sections + scores + coverage + sources |
| 9 | Citations supporting factual findings | ✅ source ids on every claim, validated |
| 10 | Understand research limitations | ✅ coverage table, failures, notes, retrieval date |
| 11 | Competitor comparison | ✅ (populated when web search is on) |
| 12 | Feasibility and differentiation assessment | ✅ |
| 13 | Save or revisit an analysis | ✅ desk, history, bookmarks, search |
| 14 | Export a report | ✅ branded PDF |

## By area

**Fully implemented (✅)**
- Landing page: nav, hero, interactive idea preview, how it works, capabilities, example preview, evidence philosophy, final CTA, footer; logo; botanical illustrations
- Idea notebook: all seven fields, only title + description required, counters, inline validation, placeholders, category chips, draft autosave, capability notice, loading and error states
- Research pipeline: understanding → search → verify → interpret → assess → synthesise → validate; multiple queries per provider; parallel providers; retries, timeouts, per-provider failure isolation
- Evidence registry with ids, provenance, timestamps, verification status, dedupe, cross-verification of papers
- Claim validator and competitor grounding (see ARCHITECTURE.md), hallucination test suite
- Evidence labels VERIFIED / INFERRED / UNVERIFIED / NOT FOUND throughout UI and PDF
- Five transparent scores with criteria, formula, inputs, sources, confidence; withheld when evidence is missing
- Evidence-only mode (no LLM)
- Report view: 16 sections, contents nav, tables, score chart, citation popovers, expandable details, coverage, sources
- Dashboard: recent analyses, statuses with live polling, saved ideas, search + search history, rerun, delete
- Clearly labelled DEMO report (fictional sources) on screen and in PDF
- PDF export with branding, overview, findings, comparison, citations, scoring method, limitations
- Persistence (SQLite locally; SQLAlchemy models + Supabase migration), rate limiting, logging, CORS, input validation
- Responsive layouts (tested 390px and 1366px), keyboard focus states, semantic HTML, reduced motion

**Partially implemented / partially verified (🟡)**
- Semantic Scholar requires `SEMANTIC_SCHOLAR_ENABLED=true` and a key. Tavily, GitHub and OpenAlex work in live runs
- Gemini, Groq and OpenRouter: each has answered in live runs; free quotas run out, and OpenRouter's free models are slow
- Heuristic (no-LLM) feature extraction is crude; with a language model the idea profile is much better
- PostgreSQL: models compile for the Postgres dialect and the migration mirrors them, but they were not run against a live Supabase database here
- Authentication: anonymous HttpOnly session cookies only (origin-checked changes, 180-day deletion, delete everything); not accounts

**Requires credentials (🔑)**
- `TAVILY_API_KEY`: competitor discovery, feature comparison, similarity and differentiation scores
- `GEMINI_API_KEY`, `GROQ_API_KEY` or `OPENROUTER_API_KEY` (any one): LLM understanding, interpretation and synthesis ("live" mode)
- Optional rate-limit keys: `CONCEPT_DESK_GITHUB_TOKEN`, `SEMANTIC_SCHOLAR_API_KEY`, `OPENALEX_API_KEY`

**Requires external deployment setup (☁️)**
- Supabase project + migration, Render service, Vercel project (see DEPLOYMENT.md)

## Known limitations

- Searches are bounded (a few queries per provider, top results only) and lexical relevance can miss products described in different vocabulary.
- App stores, patents, Product Hunt-style directories and paywalled databases are not searched.
- "Mentioned / not found" in the comparison reflects retrieved snippets only, not full product capabilities.
- Background research runs in the API process; a restart marks in-flight runs as failed. Rate limiting is per instance.
- Reports are tied to a browser's session cookie; clearing cookies loses access, and anyone who copies the cookie could read them.
- PDF fonts cover Latin scripts only.
- Scores are heuristics; they never predict commercial success.
