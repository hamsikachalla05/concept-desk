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
   `TAVILY_API_KEY`, optionally `CONCEPT_DESK_GITHUB_TOKEN`, `SEMANTIC_SCHOLAR_API_KEY`,
   `OPENALEX_API_KEY`.
4. Check `https://<service>.onrender.com/api/health`: `capabilities` shows which sources are live.

Notes: the free Render plan sleeps when idle (first request is slow) and runs one instance,
which suits the in-process background tasks and in-memory rate limiter. Do not scale to
several instances without moving both to shared infrastructure (see ARCHITECTURE.md).

## 3. Web: Vercel

1. Vercel → Add New Project → import the repo → Root directory `frontend`.
2. Framework preset Vite (also in `frontend/vercel.json`, which adds SPA rewrites and security headers).
3. Environment variable `VITE_API_URL=https://<service>.onrender.com`.
4. Deploy, then put the Vercel URL into the API's `CORS_ORIGINS`.

## Limits and proxies

Limits per network depend on knowing the visitor's real address, and that depends on the host.

- **Start command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1 --no-proxy-headers`. Never add `--proxy-headers
  --forwarded-allow-ips='*'`: that believes whatever address a visitor claims. (An earlier `render.yaml` did this.)
- **`TRUSTED_PROXY_HOPS=0`** (the default) ignores forwarded addresses. It can't be fooled, but behind a proxy all visitors share one
  network limit of 15 reports a day.
- **One worker, one instance.** Hourly limits live in memory, and reports run inside the API process.
- **Postgres.** On a host with a temporary disk, SQLite would forget the counts at each restart.

### Finding the proxy count

Render adds to `X-Forwarded-For` rather than replacing it, and does not document how many entries it adds, so measure it:

1. Start one report from the site as a normal visitor. The API log says `forwarded-for entries=N`.
2. Start another with a made-up header, using a fresh id from any UUID generator:
   `curl -X POST https://<service>.onrender.com/api/analyses -H "X-Forwarded-For: 6.6.6.6" -H "X-Desk-Id: <uuid>" -H "Content-Type: application/json" -d '{"title":"Proxy test","description":"A short test idea to count proxies.","category":"software"}'`
3. The log should now say `entries=N+1`, because the host added to the made-up one. If so, set `TRUSTED_PROXY_HOPS=N`. If it says `N`,
   the host replaced the header, and `N` is right too. Anything else: leave it at 0.
4. Too low is safe (visitors share a limit). **Too high lets visitors choose their own address.**
5. Measure again if you change host, plan or add a CDN.

The web app calls the API directly, so Vercel adds nothing. If you ever proxy `/api` through Vercel, measure again.

## Production checklist

The full list is in [DEPLOYMENT_CHECKLIST.md](DEPLOYMENT_CHECKLIST.md). In short:

- [ ] `APP_ENV=production`, real `CORS_ORIGINS` (no wildcards)
- [ ] All keys set only in Render/Vercel secret stores; `.env` never committed (`.gitignore` covers it)
- [ ] All three Supabase migrations applied; RLS enabled
- [ ] `/api/health` shows the expected capabilities
- [ ] Run one real analysis and confirm sources resolve
- [ ] Review each language model provider's data retention and training terms (see README)
- [ ] Decide on authentication before inviting the public (desk ids are not access control)
