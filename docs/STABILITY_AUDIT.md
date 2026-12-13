# Stability and performance audit (phase 1: measure, no fixes)

Date: 13 Dec 2026. Branch `stability`, cut from `eval-v2` at 5606880. `eval-v2` already includes `pdf-upload` and
`research-fixes`.

Nothing in the application was changed for this audit. The only new code is the offline fixture generator
`backend/tests/deck_factory.py`.

## How it was measured

- **Isolated audit API:** a copy of the local database, served by a second API instance on port 8001. Every language
  model and search key was blanked, so no AI call could happen. A minted test session owns the nine saved reports. The
  owner's own app on ports 8000/5173 was left running and untouched.
- **Frontend:** the production build (`vite build`, also unminified for readable component names), served by
  `vite preview` on port 5174, with the same `/api` proxy as development.
- **Browser:** headless Chrome driven over the DevTools protocol by a small Node script (built-ins only, no new
  dependencies). It records:
  - long tasks (PerformanceObserver);
  - every fetch;
  - pending network requests (CDP Network events);
  - JS heap after forced GC, DOM node and listener counts (Performance.getMetrics);
  - console errors and unhandled rejections.
  The app's browser pane could not be used for timings: it was hidden, and hidden pages throttle timers and animation.
- **Backend:** in-process timing of `render_pdf` on the saved reports; HTTP timing with concurrent requests (httpx);
  event-loop lag during a full research run replayed offline (recorded searches and model answers, no network).
- **PDF ingestion:** eight fixtures through the real `/api/uploads/pdf` endpoint (local extraction and OCR only, no AI).

The harness scripts are in the session scratchpad. They can be added to the repository if wanted.

## Confirmed root causes

### RC1. Requests through the Vite proxy sometimes never finish, and the frontend has no timeout (freezes until refresh)

This is the main cause of "screens become unresponsive until I refresh".

**Measurement: hung = no response within 4–8 s, counted per request.**

| Path | Requests | Hung |
|---|---|---|
| Direct to API, report GET (180 KB), httpx | 120 | **0** |
| Direct to API, PDF 70 KB, Node keep-alive client | 80 | **0** |
| `vite preview` proxy, report GET (180 KB) | 80 | **23** keep-alive / **12** with `Connection: close` |
| `vite preview` proxy, PDF export (70 KB) | 30 | **4–6** |
| The owner's running dev server (localhost:5173 → 8000), demo PDF (70 KB) | 30 | **3** |
| Either proxy, small responses (health, list, 57 KB demo JSON) | 240 | **0** |

- Large responses (about 64 KB and up) through Vite's dev/preview proxy intermittently stall: the API logs the
  request as served in 20–30 ms, but the browser never receives the end of the body.
- Small responses are never affected.

**In the browser (headless Chrome, production build):**
- In 3 rounds of desk → report → scroll → desk across the 9 saved reports, **3 of 27 report openings stayed on the
  loading spinner forever**.
- At that moment CDP showed the `GET /api/analyses/{id}` request still pending. React state confirmed `Analysis.data`
  was still `null`.
- After 10 more seconds: still a spinner, and no retry.
- Going back to My Desk worked; opening the report again usually worked, which matches "it works after a refresh".

**Why the UI cannot recover:**
- `frontend/src/lib/api.ts` uses `fetch` with no `AbortSignal`, no timeout and no retry.
- `Analysis.tsx` only retries on a network error (status 0), never on a stall.
- The **Export PDF** button sets one shared `busy` flag that disables *every* action button on the report (Export,
  Save, Research again, Delete) until the download finishes. A stalled export therefore locks the whole action bar.

**Production:** the deployed site goes through Vercel's rewrite to Render, not Vite's proxy, so this exact stall is a
local-development bug. But the missing timeout and recovery are product bugs: Render free instances sleep and take
30–60 s to wake, and any stalled request would freeze the same screens.

**Reproduce:**
1. Run the app as usual (`npm run dev` and the API).
2. In PowerShell, request the demo PDF through the proxy 30 times:
   `1..30 | % { (Measure-Command { try { iwr http://localhost:5173/api/demo/report/pdf -TimeoutSec 4 } catch {} }).TotalSeconds }`
3. A few requests take the full 4 s, i.e. they hung. Against `http://127.0.0.1:8000` directly, none do.

### RC2. Polling on the report page leaks after you leave it, and stale responses can overwrite state

- `Analysis.tsx` polls with a self-rescheduling `setTimeout(load, 1200)`.
- The cleanup clears only the timer id held *at unmount*. A request already in flight schedules a new timer after the
  component has gone, and that chain keeps polling every 1.2 s for as long as the run lasts.
- **Measured:** with 900 ms network latency (normal for a sleeping Render instance or a phone), leaving a running
  report kept polling in **2 of 5 trials** (1–2 extra requests per 6 s per leaked chain, accumulating with each visit).
  At 50 ms latency: 0 of 5.
- The same pattern lets a late response for report A arrive after the person has moved to report B ("Research again"
  navigates in place). Nothing checks that the response is still for the current id.
- `Desk.tsx` search has the same race: a slow response for an older query can replace a newer one.

### RC3. PDF export is rendered again on every request, as CPU-bound work in the shared thread pool

- **Rendering in-process** (reportlab, saved reports of 110–180 KB JSON):

  | Run | Time per report |
  |---|---|
  | First render in a process | 0.57 s (font loading) |
  | Later renders | **0.19–0.46 s** |

  Output: 66–76 KB, 9–11 pages, about 12 MB extra memory at peak.

- **Over HTTP:** a single export takes **0.5–1.3 s**. Retrieving the report itself takes 37–55 ms (175 KB JSON).
- **Under load:**

  | Concurrent exports | Wall time | Health check | Report GET | My Desk list |
  |---|---|---|---|---|
  | 1 | 0.7 s | up to 149 ms | 324 ms | 465 ms |
  | 4 | 2.5 s | up to 600 ms | 774 ms | 1.1 s |
  | 8 | 4.2 s | up to 2.2 s | **2.8 s** | **3.7 s** |

- **Why:** `GET /analyses/{id}/pdf` is a synchronous endpoint. It runs in Starlette's thread pool and holds the GIL
  while laying out the PDF, so every other request slows down with it.
- There is no cache: exporting the same unchanged report twice renders it twice (only the demo PDF is cached), and
  nothing stops duplicate clicks after navigating away and back.
- No AI call is involved (confirmed: the export path has no LLM code).

### RC4. Event-loop blocking during research is small

- **Measured:** a full research run replayed offline (5 real ideas, recorded searches and answers) does **0.26–0.49 s**
  of CPU work in total.
- The hot spot is `research/text.py:_strip` and `stem_set` (75k calls), from `integrity.coverage_in` and paper
  ranking, about 0.4 s.
- In a live run this is split between network awaits, so the event loop is blocked for at most a few hundred
  milliseconds at a time.
- Progress updates do a synchronous SQLite `commit()` on the event loop: about 7 per run, milliseconds each.
- PDF extraction already runs in a separate process (`uploads/worker.py`, spawn context, semaphore,
  time limit), so it does not block requests.
- **Conclusion:** research and PDF reading are *not* why the site freezes. RC1 and RC3 are.

### RC5. Presentation PDFs are read as ordinary documents

Eight fixtures went through the real upload endpoint. Title and timing results:

| Fixture | Pages | Read time | Title chosen |
|---|---|---|---|
| College project deck (UCL branding on every slide) | 9 | 1.6 s | correct |
| Startup pitch deck (brand on every slide) | 7 | 0.8 s | correct |
| Diagram-heavy deck | 4 | 0.9 s | correct |
| Scanned deck (no text layer, OCR) | 3 | 2.5 s | correct |
| Research paper with running header | 3 | 0.9 s | correct |
| Mixed text and pictures | 3 | 2.0 s | correct |
| Scanned document | 1 | 1.4 s | correct |
| Business plan | 1 | 0.8 s | correct |

- **Titles are right today.** One saved report on this machine is titled "UCL", with a figure caption as its
  description. It came from an older PDF build, before the `pdf-upload` title fixes, so the current code no longer
  takes the institution as the title.
- **What goes wrong with decks:**
  - **No presentation mode.** Nothing in `app/uploads` detects slides (no landscape or slide-shape check, no
    per-slide title or bullet model). Slides are treated as document pages.
  - **Agenda slides pollute the fields.** The college deck's *solution* field begins "• Proposed System • Results
    • Conclusion • Detect wet, dry…": the agenda, the objectives and the method run together. Its *description* draws
    on 6 slides, including "Thank You".
  - **Diagrams lose their meaning.** The diagram deck yields no problem or solution at all. Its description is a
    string of box labels ("Pipeline PIR trigger Capture TinyML detector …"). Flow and arrows are lost.
  - **Vector charts and diagrams are not recognised or flagged.** The pitch deck's bar chart (drawn as rectangles)
    gave **no visual at all**. The college deck's architecture diagram is marked "read_from_text_layer", so the
    reviewer is never told it was not interpreted.
  - **Branding stays in the page text** ("UCL", the footer, "7 / 9"). The draft's repeated-line filter hides it from
    the title, but it reaches the AI draft prompt.
  - **Audience is never found in the decks**, and the category stays empty for all three decks.
- **What is good:**
  - Slide order and page references are kept (each field lists its source pages).
  - Numbers survive (68%, 4.2B, 94%).
  - Tables come through as rows.
  - OCR reads image-only slides.
  - Consent gating and limits are intact.

### Not a cause (measured)

- **Memory:** the JS heap after GC was 2.3 MB at the start and **4.0–4.6 MB after 3 rounds** of 9 reports (27
  openings). No growth: DOM nodes and listeners return to baseline (192–231 listeners). The API process stays
  around 106–108 MB while rendering PDFs.
- **Long tasks:**
  - Only 2 in 27 report openings, of 88 and 95 ms, both on the two largest reports.
  - Opening a report takes 110–274 ms, and going back to My Desk 65–167 ms.
  - Scrolling a 19,000 px report has no long tasks.
- **Errors:** no console errors or unhandled promise rejections in any run.
- **Payloads:** the largest report is 175 KB of JSON and the main bundle 118 KB gzipped. The report view is split
  out (10 KB gzipped).
- **Polling volume:** My Desk polls every 2.5 s only while something is running; a report page polls every 1.2 s
  while running. This is acceptable once RC2 is fixed.
- **Animations:** only CSS spinners and short transitions; nothing measurable.

## Proposed targeted fixes (not implemented; waiting for approval)

| # | Fix | Expected impact | Risk |
|---|---|---|---|
| F1 | `api.ts`: every request gets an `AbortController` with a timeout (15 s reads, 60 s exports and uploads), one automatic retry for idempotent GETs, and the caller's signal. | No permanent spinners; a stalled request recovers in ≤ 15 s. | Low |
| F2 | `Analysis.tsx` / `Desk.tsx`: abort in-flight requests on unmount or id change; ignore responses for an old id or query; a polling loop that cannot outlive the page. | Removes RC2: leaks and stale overwrites. | Low |
| F3 | Report actions: a separate busy state per action, so a running export never disables Save or Delete; a visible "Preparing PDF…" with a cancel and a clear error; a guard against duplicate exports. | Removes the locked action bar. | Low |
| F4 | Export: cache the rendered PDF by (analysis id, report version: completed_at plus methodology); invalidate on rerun or delete; ownership is still checked before serving. Render off the request thread with a small bounded pool (1–2 renders at once). | A repeat export takes about 30 ms instead of 0.5–1.3 s; 8 simultaneous exports no longer slow report pages by 2–3 s. | Low. PDFs are about 70 KB. A small in-memory LRU (≤ 20 MB), no disk. |
| F5 | Local dev: talk to the API directly (`VITE_API_URL=http://127.0.0.1:8000` with CORS for localhost) or pin and work around the proxy stall. | Removes the stall locally. | Low; development only. |
| F6 | Presentation mode in `uploads/draft.py`, used when most pages are landscape or slide-shaped with short lines: classify the document (paper, document, presentation, scanned, mixed); per-slide title and bullet levels; agenda, "thank you" and team slides marked as navigation; repeated branding and slide numbers removed before drafting. | The deck fields come out right; the title rule already works. | Medium; covered by the new fixtures. |
| F7 | Visuals: detect vector diagrams and charts (shape density, not only images); flag any visual that was not interpreted ("Slide 4: bar chart, not interpreted"); offer the top 2–3 for the existing consent-gated vision call, never every slide. | Charts and diagrams are seen and flagged. | Medium |
| F8 | Backend hygiene: move the progress `commit()` and the final report save off the event loop (`to_thread`); cache `stem` results (`functools.lru_cache`) to roughly halve the 0.4 s of text work. | Smoother concurrency during research. | Low |

To verify fixes I would turn the headless Chrome harness into a repeatable end-to-end check, covering: repeated
navigation, exports in a loop, an export during a run, failed and slow requests, and memory after many reports. It
needs no new dependency: Node built-ins plus the installed Chrome.
