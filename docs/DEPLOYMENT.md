# Deployment

Nothing has been deployed. These steps need your accounts; none incur charges on free tiers.

## 1. Database: Supabase

1. Create a project at supabase.com.
2. SQL editor → paste and run `supabase/migrations/0001_init.sql`, then `0002_caches.sql`, then `0003_usage.sql`
   (or `supabase db push` with the Supabase CLI).
3. Project settings → Database → Connection string (URI, session pooler) → this is `DATABASE_URL`.
   The API rewrites `postgres://`/`postgresql://` to the psycopg 3 driver automatically.

Row level security is enabled with no policies, so the public anon key cannot read the
tables; only the API's database role can.

## 2. API: Render

1. Push the repository to GitHub (private is fine).
2. Render → New → Blueprint → select the repo. `render.yaml` defines `concept-desk-api`
   (root `backend/`, `pip install -r requirements.txt`, `uvicorn app.main:app`, health check
   `/api/health`).
3. Fill the secret env vars in the Render dashboard: `DATABASE_URL`, `CORS_ORIGINS`
   (your Vercel URL, e.g. `https://concept-desk.vercel.app`), `GEMINI_API_KEY`, `GEMINI_MODEL`,
   `GROQ_API_KEY` and `OPENROUTER_API_KEY` (optional fallbacks),
   `TAVILY_API_KEY`, optionally `CONCEPT_DESK_GITHUB_TOKEN` and `OPENALEX_API_KEY`.
   OpenAlex is primary. For optional Semantic Scholar set `SEMANTIC_SCHOLAR_ENABLED=true`
   and supply `SEMANTIC_SCHOLAR_API_KEY` as a server secret. Restart the backend.
4. Check `https://<service>.onrender.com/api/health`: `capabilities` shows which sources are live.

Notes: the free Render plan sleeps when idle (first request is slow) and runs one instance,
which suits the in-process background tasks and in-memory rate limiter. Do not scale to
several instances without moving both to shared infrastructure (see ARCHITECTURE.md).

## 3. Web: Vercel

1. Vercel → Add New Project → import the repo → Root directory `frontend`.
2. Framework preset Vite (also in `frontend/vercel.json`, which adds SPA rewrites and security headers).
3. In `frontend/vercel.json`, set the destination of the `/api/:path*` rewrite to `https://<service>.onrender.com/api/:path*`.
   Vercel then forwards the site's `/api` to Render, so the browser only ever talks to the site's own address: the session cookie
   is first-party and the Content-Security-Policy can stay at `connect-src 'self'`.
4. Leave `VITE_API_URL` empty.
5. Deploy, then put the Vercel URL into the API's `CORS_ORIGINS` and set `BEHIND_VERCEL_FORWARD=true` on the API.

## Limits and proxies

Limits per network depend on knowing the visitor's real address, and that depends on the host.

- **Start command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1 --no-proxy-headers`. Never add `--proxy-headers
  --forwarded-allow-ips='*'`: that believes whatever address a visitor claims. (An earlier `render.yaml` did this.)
- **`TRUSTED_PROXY_HOPS=0`** (the default) ignores forwarded addresses. It can't be fooled, but behind a proxy all visitors share one
  network limit of 15 reports a day.
- **One worker, one instance.** Hourly limits live in memory, and reports run inside the API process.
- **Postgres.** On a host with a temporary disk, SQLite would forget the counts at each restart.

### Capacity, budgets and free models (beta)

- **`MAX_CONCURRENT_REPORTS=2`**: reports researched at once on this server. A third visitor gets "Concept Desk is researching
  other ideas right now… your saved reports are still available" (503, Retry-After 60), and none of their daily allowance is used.
  PDF reading already runs one worker process at a time (`PDF_MAX_WORKERS`); PDF exports render one at a time (`PDF_RENDER_SLOTS=1`)
  and are cached (`PDF_CACHE_MB=16`), so a repeat download costs nothing.
- **Budgets.** `LIMIT_LLM_TOKENS_PER_DAY` (reports), `LIMIT_PDF_TOKENS_PER_DAY` (AI drafts of PDFs) and
  `LIMIT_LLM_TOKENS_PER_MONTH` (everything). All count the tokens the providers report for every attempt, including failed
  ones, retries and fallbacks. When a report budget is used up, reports are made from the evidence alone; AI drafts are refused.
- **Free models only.** `LLM_FREE_MODELS_ONLY=true` (default) leaves OpenRouter out unless both its model ids end in `:free`.
  Gemini and Groq cannot be checked from here: they bill only if billing is turned on for the key's account, so use keys from
  accounts **without billing enabled**. Then a used-up free quota is an error (the next provider is tried, or the report is
  made from evidence alone), never a charge. Default chain: Gemini 3.5 Flash / Flash-Lite (free tier) → Groq gpt-oss-120b /
  20b (free tier) → OpenRouter `:free` models.

### Statistics

`GET /api/admin/stats?days=30` with header `X-Admin-Token: <ADMIN_TOKEN>` returns counts only: browsers that started research
(unique per day), new and returning browsers, reports started / completed / failed, average report time, PDF uploads, AI drafts
and exports, tokens by provider, requests refused for capacity or quota, and today's budgets. Set `ADMIN_TOKEN` to a random
string of at least 24 characters (e.g. `python -c "import secrets; print(secrets.token_urlsafe(32))"`). Without it the endpoint
does not exist. Requests from web pages are refused; use curl:

    curl -H "X-Admin-Token: $ADMIN_TOKEN" https://<your-api>.onrender.com/api/admin/stats

No idea text, report, address or cookie is stored for statistics: a browser is counted by a one-way hash of its session hash.

### Finding the proxy count

Render adds to `X-Forwarded-For` rather than replacing it, and does not document how many entries it adds, so measure it:

1. Start one report from the site as a normal visitor. The API log says `forwarded-for entries=N`.
2. Start another with a made-up header (curl sends no cookie, so it gets a fresh desk):
   `curl -X POST https://<service>.onrender.com/api/analyses -H "X-Forwarded-For: 6.6.6.6" -H "Content-Type: application/json" -d '{"title":"Proxy test","description":"A short test idea to count proxies.","category":"software"}'`
3. The log should now say `entries=N+1`, because the host added to the made-up one. If so, set `TRUSTED_PROXY_HOPS=N`. If it says `N`,
   the host replaced the header, and `N` is right too. Anything else: leave it at 0.
4. Too low is safe (visitors share a limit). **Too high lets visitors choose their own address.**
5. Measure again if you change host, plan or add a CDN.

**Behind the Vercel forward** (the default `vercel.json`), every request reaches Render from Vercel's servers, so the visitor's
address cannot be trusted. Set `BEHIND_VERCEL_FORWARD=true`: limits per network are then skipped, and the limits per browser
(3 a day, `RATE_LIMIT_ANALYSES_PER_HOUR` an hour) and for everyone (20 a day) apply. The proxy count below is only needed if the
site calls the API directly.

## Production checklist

The full list is in [DEPLOYMENT_CHECKLIST.md](DEPLOYMENT_CHECKLIST.md). In short:

- [ ] `APP_ENV=production`, real `CORS_ORIGINS` (no wildcards)
- [ ] All keys set only in Render/Vercel secret stores; `.env` never committed (`.gitignore` covers it)
- [ ] All three Supabase migrations applied; RLS enabled
- [ ] `/api/health` shows the expected capabilities
- [ ] Run one real analysis and confirm sources resolve
- [ ] Review each language model provider's data retention and training terms (see README)
- [ ] Decide on authentication before inviting the public (an anonymous cookie is not an account)

## Anonymous sessions

The API gives each browser a random 256-bit token in an `HttpOnly`, `SameSite=Lax` cookie (`__Host-cd_session`, `Secure`, in
production) that lasts `DATA_RETENTION_DAYS` and is renewed on each visit. The database stores only the token's SHA-256 hash as the
desk id. Requests that change something must carry an `Origin` (or `Referer`) from `CORS_ORIGINS`; others are refused with `403`.
Ideas and reports older than `DATA_RETENTION_DAYS` (180) are deleted at start-up and every `CLEANUP_INTERVAL_HOURS`, with their
saved model answers; expired saved searches and pages go at the same time.
