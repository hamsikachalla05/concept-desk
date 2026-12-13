# Private beta deployment checklist (5–8 invited friends)

Use this to deploy the Supabase database, the Render API and the Vercel website. It lists names only, never secret values.
For more detail, see `docs/DEPLOYMENT.md`. **Do not push or deploy until the owner approves.**

## 0. Before you start

1. Rotate every key that was ever in a local `.env` or pasted anywhere: Gemini, Groq, OpenRouter, Tavily, the GitHub token,
   OpenAlex and Semantic Scholar. Create new ones and put them only in the Render dashboard.
2. Use accounts **without billing**. Turn billing off for the Google AI Studio (Gemini) project and the Groq account. In OpenRouter,
   use only `:free` model ids. Supabase, Render and Vercel should all be on their free plans with no card.
3. Make an admin token. Run this locally and keep the result in a password manager:

   ```powershell
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

4. Push `main` to GitHub, once the owner approves: `git push origin main`. This is a normal fast-forward push. GitHub has only
   `main` at 04e5573, which never contained the original research text, and both rewrites left it unchanged. Push only `main`.
   The other local branches are not needed for deployment.

## 1. Supabase (database)

1. Create a new project on the free plan, in a region close to the Render region. Save the database password in a password
   manager.
2. In the SQL editor, run the migrations in order, one at a time, and check that each succeeds:
   1. `supabase/migrations/0001_init.sql`
   2. `0002_caches.sql`
   3. `0003_usage.sql`
   4. `0004_pdf_notes.sql`
3. Get the connection string from Project settings → Database → Connection string → URI → **Session pooler**. This is
   `DATABASE_URL`, and it has the form `postgresql://postgres.<project-ref>:<password>@<region>.pooler.supabase.com:5432/postgres`.
   The API switches it to the psycopg 3 driver itself.
4. Leave Row Level Security as the migrations set it. The website never talks to Supabase directly; only the API does.

## 2. Render (API)

1. Create a new **Web Service** from the GitHub repository, on the free plan.
   - **Recommended: Docker runtime.** Set the root directory to `backend` and the Dockerfile path to `backend/Dockerfile`. This
     installs Tesseract, so scanned PDFs can be read by OCR. The Dockerfile already sets the start command and `APP_ENV`.
   - `render.yaml` uses the **Python** runtime instead. That works, but it has no Tesseract, so text inside scanned pages and
     images in PDFs is not read. With the Python runtime:
     - build command: `pip install -r requirements.txt`
     - start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1 --no-proxy-headers`
     - `PYTHON_VERSION=3.13.1`
2. Set the health check path to `/healthz`. Only this empty liveness response is public.
3. Set these environment variables. Names only; enter the values in the dashboard.

   | Name | What |
   |---|---|
   | `APP_ENV` | `production` |
   | `BETA_PASSWORD` | Generate a random 32-character alphanumeric password. Store the same secret in Vercel. Keep it separate from admin and database credentials. |
   | `RATE_LIMIT_ANALYSES_PER_HOUR`, `LIMIT_REPORTS_PER_DESK_PER_DAY` | Both `0` for this shared beta |
   | `LIMIT_REPORTS_TOTAL_PER_DAY` | `20` across everyone. Keep public limits enabled. |
   | `DATABASE_URL` | the Supabase session pooler URI |
   | `CORS_ORIGINS` | the Vercel URL, for example `https://<project>.vercel.app` (comma-separated if more than one) |
   | `BEHIND_VERCEL_FORWARD` | `true`: the website forwards `/api`, so limits per network are skipped |
   | `TRUSTED_PROXY_HOPS` | `0` |
   | `ADMIN_TOKEN` | the token from step 0.3 |
   | `DATA_RETENTION_DAYS` | `180` |
   | `GEMINI_API_KEY`, `GEMINI_MODEL` | the Gemini key, from an account without billing |
   | `GROQ_API_KEY` | Groq |
   | `OPENROUTER_API_KEY` | OpenRouter (only `:free` models are used: `LLM_FREE_MODELS_ONLY` defaults to `true`) |
   | `TAVILY_API_KEY` | web search |
   | `CONCEPT_DESK_GITHUB_TOKEN` | a read-only token (no scopes) for repository search |
   | `OPENALEX_API_KEY` (optional), `OPENALEX_MAILTO` (optional) | papers |
   | `SEMANTIC_SCHOLAR_ENABLED` | `false` (it is often rate-limited; OpenAlex is the main academic index) |
   | `TESSERACT_CMD` | only if OCR cannot find Tesseract; the Docker image puts it on the PATH |

   Keep these safeguards at their defaults, see section 5.
   - `MAX_CONCURRENT_REPORTS`
   - `LIMIT_LLM_TOKENS_PER_DAY`
   - `LIMIT_LLM_TOKENS_PER_MONTH`
4. Deploy. Open `https://<service>.onrender.com/api/health` and expect a password prompt before any provider metadata. The free plan sleeps
   when idle, so the first request after a while takes about a minute.

## 3. Vercel (website)

1. Create a new project from the same repository. Set the root directory to `frontend` and the framework to Vite.
   - build command: `npm run build`
   - output directory: `dist`
   - Set the server-side secret `BETA_PASSWORD` in Production. Do not use a VITE_ prefix or expose it to previews. Missing or invalid passwords block access.
   - Use HTTPS only. Confirm that the API rewrite points to your own Render service before entering any credentials.
2. In `frontend/vercel.json`, the `/api/:path*` rewrite points to `https://concept-desk-api.onrender.com`. If the Render service
   has a different name, change that URL, then commit (with approval) before deploying.
3. Deploy. Then put the final Vercel URL into Render's `CORS_ORIGINS` and redeploy the API.

## 4. Smoke tests after deploying (about 10 minutes; one real report only)

1. Without credentials check for HTTP 401 on the website, deep links, assets, the proxied API and direct Render API. Only Render's `/healthz` returns 204. Then use username `beta` and the shared password. `GET /api/health` through the website should return `ok`.
2. The home page loads. The example report opens on **Deep Research**, and the Quick Brief tab works.
3. Both example PDFs download: Deep Research and Quick Brief.
4. Run **one** real investigation with a short idea. It finishes, opens on Deep Research, and both PDF exports work.
5. Upload a small text PDF and draft the idea from it. Upload a scanned PDF too, if OCR is set up.
6. Check the admin stats:
   ```powershell
   curl.exe -u beta -H "X-Admin-Token: <token>" https://<service>.onrender.com/api/admin/stats
   ```
   It shows today's reports, tokens and limits. Without the header it answers 404.
7. Verify the global allowance and token usage in stats. Test exhaustion offline rather than wasting live quota.
8. Open the site in a private window. It is a new desk, and the first browser's reports are not visible there.

## 5. Limits already in the code (confirmed 13 Dec 2026)

All of these are counted in the database, so a restart does not reset them. They are on whenever `APP_ENV` is not development or
test.

| Safeguard | Where | Default | For 5–8 friends |
|---|---|---|---|
| Reports per browser (desk) per day | `app/limits.py:110`, `config.py:122` | 3 | 0 (disabled) |
| Reports per network per day | `limits.py:112`, `config.py:123` | 15, skipped behind the Vercel forward | n/a |
| Reports for everyone per day | `limits.py:113`, `config.py:124` | 20 | 20 |
| One report at a time per browser | `limits.py:120-122` | on | keep |
| Reports per browser per hour | `routers/analyses.py:57`, `config.py:118` | 6 | 0 (disabled) |
| Reports running at once (server) | `routers/analyses.py:275`, `config.py:134` | 2 | keep 2 (512 MB host) |
| Language-model tokens per day | `limits.py:141`, `config.py:129` | 250,000; reports become evidence-only after that | keep |
| Tokens per month (retries and fallbacks included) | `limits.py:130`, `config.py:132` | 5,000,000 | keep |
| PDF uploads per browser / everyone per day | `config.py:160-162` | 3 / 20 | keep |
| PDF draft tokens per day | `config.py:163` | 100,000 | keep |
| Free models only | `llm/providers.py:452`, `config.py:136` | on | keep |
| Retries and waits | `config.py:63-64, 108-109` | 2 retries, 10 s max wait | keep |

Each browser has its own anonymous desk cookie. Clearing cookies loses desk access. The shared limit resets at midnight UTC.
Anyone with the shared password can use the remaining allowance. Rotate it on both hosts and redeploy both to revoke access.
Remove old deployments if they remain accessible with the old password.

## 6. Inviting friends

1. Send the Vercel URL and username `beta` privately. Share only the beta password via a secure channel.
2. Tell them:
   - it is a beta;
   - the group shares 20 reports daily, one at a time per browser;
   - reports take a few minutes;
   - they should not paste confidential or unpublished research, because ideas are sent to third-party AI and search
     services.
3. Check `/api/admin/stats` once a day.

## 7. Rolling back

- **Website:** in Vercel → Deployments, choose an earlier deployment and click "Promote to Production" (instant).
- **API:** in Render → the service → Events/Deploys, choose an earlier deploy and click "Rollback". Or set `LLM_PROVIDER=none`,
  so reports become evidence-only and no language-model calls are made.
- **Stop all new reports:** set `LIMIT_REPORTS_TOTAL_PER_DAY=1` (or suspend the Render service). Saved reports stay readable while
  the service runs.
- **Database:** the migrations only add tables. Supabase free projects have no point-in-time restore, so before any risky change
  export a backup from Database → Backups, or run `pg_dump` with the session pooler URI.
- **Leaked key:** revoke it at the provider, create a new one, update it in Render and redeploy.
