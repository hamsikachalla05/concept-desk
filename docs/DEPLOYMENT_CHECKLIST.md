# Deployment checklist

Nothing has been deployed. Steps in detail: [DEPLOYMENT.md](DEPLOYMENT.md).

## 1. Before you start

- [ ] **Replace every API key** that has ever been pasted into a chat or email. Make new ones, delete the old.
- [ ] Use separate keys for the public site and your own machine.
- [ ] Read each model provider's data terms (links in the [README](../README.md#language-models)) and decide whether their free tiers are
      acceptable for other people's ideas. Say on the site that ideas are sent to them.
- [ ] Keep the GitHub repository private until you have decided otherwise.
- [ ] `cd backend && pytest`, then `cd frontend && npm test && npm run build`: all pass.

## 2. Database (Supabase Postgres)

Run in this order, once each, in the SQL editor:

- [ ] `supabase/migrations/0001_init.sql`: ideas, reports, sources
- [ ] `supabase/migrations/0002_caches.sql`: saved searches and model answers
- [ ] `supabase/migrations/0003_usage.sql`: daily limits. Without it, starting a report fails
- [ ] Row level security shows as on for all seven tables, with no policies
- [ ] The public ("anon") key is not used anywhere; the API connects with `DATABASE_URL` only

This final round adds no migrations. The `methodology` field is inside the saved report. Reports made before it open with a notice.

## 3. API (Render)

Hosting requirements:

- [ ] Python 3.13 or newer, HTTPS (Render provides it)
- [ ] **Exactly one instance and one worker.** Hourly limits and running reports are held in memory
- [ ] Start command exactly as in `render.yaml`, with `--no-proxy-headers`
- [ ] Requests can run for 7 minutes in the background. The free plan sleeps when idle, which can interrupt a report whose page was closed;
      it is then marked failed and can be run again

| Variable | Needed? | Default | Notes |
|---|---|---|---|
| `APP_ENV` | **Yes** | `development` | `production`. Turns on the limits |
| `DATABASE_URL` | **Yes** | local SQLite | Supabase connection string. Secret |
| `CORS_ORIGINS` | **Yes** | localhost | Your site's exact address, no `*` |
| `TRUSTED_PROXY_HOPS` | **Yes** | `0` | Start at 0, then [measure](DEPLOYMENT.md#finding-the-proxy-count) |
| `TAVILY_API_KEY` | **In practice** | none | Without it no competitors are found. Secret |
| `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY` | **At least one** | none | With none, every report is evidence-only. Secret |
| `CONCEPT_DESK_GITHUB_TOKEN` | Recommended | none | No permissions needed. Secret |
| `OPENALEX_API_KEY`, `SEMANTIC_SCHOLAR_API_KEY` | Optional | none | Secret |
| `OPENALEX_MAILTO` | Optional | none | Sent to OpenAlex as your contact address |
| `LIMIT_REPORTS_PER_DESK_PER_DAY` | Optional | `3` | 0 switches a limit off |
| `LIMIT_REPORTS_PER_IP_PER_DAY` | Optional | `15` | |
| `LIMIT_REPORTS_TOTAL_PER_DAY` | Optional | `20` | The one that always holds |
| `LIMIT_LLM_TOKENS_PER_DAY` | Optional | `250000` | Then reports are evidence-only |
| `RATE_LIMIT_ANALYSES_PER_HOUR` | Optional | `6` | Per browser; five times this per network |
| `PUBLIC_LIMITS` | Leave unset | | `false` would switch the limits off |
| `LLM_PROVIDER`, `LLM_PROVIDER_ORDER` | Optional | `gemini`; `gemini,groq,openrouter` | `LLM_PROVIDER=none` switches models off |
| `GEMINI_MODEL`, `GEMINI_MODEL_FAST`, `GEMINI_MODEL_STRONG`, `GROQ_MODEL_*`, `OPENROUTER_MODEL_*`, `LLM_JSON_SCHEMA_MODELS` | Optional | see `.env.example` | If you leave `GEMINI_MODEL` empty in Render, delete the entry |
| `OPENROUTER_ALLOW_DATA_COLLECTION` | Leave `false` | `false` | `true` lets hosts keep people's ideas |
| `REPORT_MAX_SECONDS`, `SEARCH_STAGE_MAX_SECONDS`, `LLM_REQUEST_TIMEOUT_SECONDS`, `LLM_RUN_BUDGET_SECONDS`, `LLM_MAX_RATE_LIMIT_RETRIES`, `LLM_MAX_RETRY_WAIT_SECONDS`, `HTTP_*` | Optional | 420, 120, 60, 240, 2, 10 | Time limits |
| `CACHE_ENABLED`, `LLM_CACHE_TTL_DAYS`, `SEARCH_CACHE_TTL_HOURS` | Optional | `true`, 7, 24 | |
| `READ_FULL_PAGES`, `MAX_FULL_PAGES`, `MAX_OFFICIAL_SITE_LOOKUPS`, `VERIFY_URLS`, `MAX_*_QUERIES` | Optional | `true`, 8, 3, `true`, 4/3/3 | How much is searched; affects Tavily credits |

## 4. Website (Vercel)

- [ ] Root directory `frontend`
- [ ] `VITE_API_URL` = the API's address. It is public, so put no secrets in any `VITE_` variable
- [ ] Put the site's address into the API's `CORS_ORIGINS`

## 5. Check the live site before sharing it

- [ ] `/api/health` lists the services you expect
- [ ] The example report shows DEMO DATA
- [ ] A real report finishes, its links open and the PDF downloads
- [ ] A second browser can't open the first one's report address (it should say not found)
- [ ] A fourth report from one browser in a day is refused
- [ ] `TRUSTED_PROXY_HOPS` measured and set; a forged address doesn't get round the limit
- [ ] The API log contains no ideas or keys

To go back: redeploy the previous version in Render and Vercel. There are no database changes to undo.

## 6. Known limitations

**Accuracy**
- Claims are checked by comparing words, dates, figures and names. A sentence that uses a source's words but twists their meaning can
  still pass. Labels are now strict, so some true statements are marked INFERRED.
- Whether a source is independent is judged from its address and wording. Unfamiliar sites count as unclear, so real needs on them are
  shown as possibilities. A listed site can still carry paid content.
- Strict repository rules will drop some useful code, especially when its description is short or not in English.
- Scores are rough judgements on five levels, not measurements. Two runs of one idea can differ.
- Unusual ideas and physical services get thinner results than software.
- App stores, patents and paywalled sources are not searched.

**Capacity**
- Free model quotas run out. Reports then use a slower model, or become evidence-only and say so.
- Semantic Scholar often refuses searches without a key; OpenAlex still covers papers.
- One instance only. A restart interrupts reports that are running.

**Privacy**
- There are no accounts. A random id in the browser is all that protects a desk: anyone who gets hold of it can read that desk, and
  clearing site data loses it. Add sign-in before inviting people to submit confidential ideas.
- Ideas are sent to the model provider that answers, and search words taken from them to the search services.
- Deleting a report deletes its idea and saved model answers. Saved searches, which hold no link to the idea, go after 24 hours.

**Limits**
- Someone switching networks can use more than their share; the overall daily limit still holds.
- The exact proxy count on Render is not documented, so it has to be measured after deploying.
- Simultaneous requests were tested against SQLite. The same code has not been run against a live Postgres database.
