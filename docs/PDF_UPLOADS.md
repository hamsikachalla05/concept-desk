# PDF uploads

Start an idea from a PDF: the file is read on the Concept Desk server, the idea form is filled
from it, and the person reviews and edits every field before any research starts. Only if they
agree is the extracted content sent to an AI model, to draft the form and describe pictures.

PDF only. Images, Word (.docx) and text files are refused, even when renamed to `.pdf`.

## Flow

1. **Upload** (`POST /api/uploads/pdf`). The browser sends the file itself as the request body
   (`Content-Type: application/pdf`, file name in `X-Filename`). No AI is involved.
2. **Read** in a separate worker process, page by page (below). The response has every page's
   text, every visual with its status and a preview, a **local draft** of the form made by simple
   rules, the limitations of this reading, and a one-time ticket for an AI draft.
3. **Review.** The form's empty fields are filled; fields with the person's own text are kept,
   with a "Replace" button. The review panel shows page references for each field, every visual
   (including skipped ones), and the full extracted text page by page.
4. **Optional AI draft** (`POST /api/uploads/draft`), only after the person ticks the consent box,
   which names each provider, what it receives (text, or text and pictures) and its data-use
   terms. The person picks which pictures are sent (at most 6; the likely charts and diagrams are
   ticked by default, skipped ones can be added).
5. **Submit** with the existing button. Nothing from the PDF is analysed or stored before this.

## Reading a PDF (`backend/app/uploads/extract.py`)

Every page is examined on its own. OCR is not only a fallback for a PDF with no text.

| Page | How it is read |
|---|---|
| Text | Its text layer |
| Text layer unreadable (broken font, mostly symbols) | Treated as having no text; OCR instead |
| Scanned (little or no text, one picture covering ≥ 50% of the page) | Rendered and OCR'd whole; the OCR text becomes the page's text |
| Mixed (text plus pictures or drawings) | Text layer, plus each significant picture rendered and OCR'd on its own (a screenshot of text inside a text PDF is read) |
| Visual only, or blank | Listed as such |

Pictures come from the page's image objects; drawings (charts, flowcharts, diagrams drawn as
vector shapes) from clusters of its vector paths. Each visual ends with one status and a reason:

| Status | Meaning |
|---|---|
| `read_by_ocr` | Its text was read by OCR (English) |
| `read_from_text_layer` | A table or labelled drawing whose text is in the page text |
| `decorative_skipped` | Looks decorative: smaller than 48 px or 2% of the page, the same picture on 3+ pages (logo, header), or a full-page picture behind text |
| `needs_ai` | Large (≥ 10% of the page) and OCR found fewer than 8 words or was unsure, or a drawing of 20+ paths: a chart, diagram, photo or screenshot that needs an image-capable model |
| `interpreted_by_ai` | Described by the AI model (after consent) |
| `not_interpreted` | Could not be read, with why: OCR not installed, OCR timed out, too large to decode safely, no image-capable model, over the 6-picture limit, every image-capable model failed, the model could not read it |
| `not_processed` | Its page was not reached before the time limit |

The decorative rules are a guess. Skipped visuals stay in the list with a preview, and the person
can send any of them to the AI model. Lines, borders and underlines too small to be drawings are
counted in the page's notes. Nothing is dropped without being listed.

The approach (text layer first, Tesseract OCR next, a plain "could not be read" message last) is
taken from `resume-analyzer-backend` (MIT). That code runs OCR only when the whole document has
no text and swallows every error into an empty result; this one works per page and per visual and
reports each failure. It uses **pypdfium2** (BSD/Apache) rather than PyMuPDF, which is AGPL.

## The draft

**Local** (no AI, `uploads/draft.py`): the first short line is the title; text under headings
such as *Problem*, *Audience*, *Solution*, *Technology* goes to those fields (a heading's section
ends with its page); *Abstract*/*Summary*/*Overview* or the first general text is the description
(or, with no general text, the solution and problem copied); everything else, with OCR text from
pictures, goes to **Notes from your PDF**, each piece labelled `[p. N]`. Fields are cut at the end
of a sentence, never mid-word, and every cut is flagged with how many characters and which pages
were left out.

**AI** (with consent): one request to the provider router with the labelled page text and the
chosen pictures. The answer gives each field, the pages it came from, a reading of each picture,
and what was condensed or omitted. Then it is checked:

- lengths: anything over a field's limit is cut at a sentence and flagged;
- page references: pages that were not sent are removed and flagged; a field with none is flagged;
- wording: a field where most content words do not appear in the PDF (or the picture readings) is flagged "check this";
- picture readings: only for pictures that were sent; any sent picture without one is `not_interpreted`.

### Notes from your PDF

A new optional idea field, `pdf_notes`, up to 3,000 characters, for details that fit no other
field. The person can edit or clear it. It is stored with the idea, read by the understanding step
of the research (the prompt says it is the submitter's own material), and included in the idea's
fingerprint only when not empty, so ideas without notes keep their saved results.

## Models and images

- Images go only to models that accept them: Gemini (always), and Groq or OpenRouter models listed
  in `LLM_VISION_MODELS` (none by default; the default Groq and OpenRouter models read text only).
  The router skips any other model for a request with images.
- If every image-capable model fails, the text is drafted by any configured model without the
  pictures, and the pictures are flagged `not_interpreted`. If every model fails, the response is
  `502` and the local draft stays as it was.
- Drafts are `private`: never read from or written to the model-answer cache, and never shared
  with an identical request.
- The document is untrusted data: it sits between `<<<DOCUMENT` and `DOCUMENT>>>` markers, and the
  instructions tell the model never to follow instructions in it. The only thing the model can
  produce is the form's JSON, which is validated as above. No link in a PDF is ever followed, and
  no request is made except to the configured model providers (a test checks this).

## Limits and safety

| | Default | Setting |
|---|---|---|
| File size (checked from the header, and while reading: the server stops at the limit) | 10 MB | `PDF_MAX_BYTES` |
| Pages (checked before any page is rendered) | 30 | `PDF_MAX_PAGES` |
| Whole extraction, then the worker process is killed | 90 s | `PDF_TIMEOUT_SECONDS` |
| One OCR run (a page or a figure) | 20 s | `PDF_OCR_TIMEOUT_SECONDS` |
| OCR runs per document | 40 | `PDF_MAX_OCR_REGIONS` |
| Previews per document | 24 | `PDF_MAX_PREVIEWS` |
| Embedded picture size decoded at all | 40 megapixels | `PDF_MAX_IMAGE_PIXELS` |
| Rendering for OCR | 2,400 px longest side | `PDF_RENDER_MAX_SIDE` |
| Extraction processes at once (whole server); queue wait | 1; 20 s | `PDF_MAX_WORKERS`, `PDF_QUEUE_WAIT_SECONDS` |
| Pictures per AI draft | 6 | `PDF_MAX_VISION_IMAGES` |
| Text per AI draft (later pages are listed as not sent) | 60,000 characters | `PDF_MAX_PROMPT_CHARS` |
| AI draft ticket | 30 minutes, one use, this browser only | `PDF_TICKET_MINUTES` |
| Uploads per browser / network / everyone, per day | 3 / 10 / 20 | `LIMIT_UPLOADS_PER_DESK_PER_DAY`, `..._PER_IP_...`, `..._TOTAL_...` |
| Model tokens for AI drafts, per day (separate from reports) | 100,000 | `LIMIT_PDF_TOKENS_PER_DAY` |

- **Order of checks.** Type and size from the headers first; then the daily upload limits are
  taken, each in one database statement (`limits.take_upload`); then the body is read with the size
  cap; then the PDF signature (`%PDF-` in the first 1 KB) is checked. Only then is anything parsed.
  An upload refused before parsing (not a PDF, too large, empty, server busy) is given back.
- **Tokens.** An estimate is reserved atomically before the AI call (`reserve_pdf_tokens`) and
  replaced by the real count afterwards, so two drafts at once cannot both take the last of the budget.
- **Network limits behind the website's forward.** In production the website forwards `/api` to
  the API, so every request comes from the forwarder and visitors' addresses are not known
  (`BEHIND_VERCEL_FORWARD=true`). There the per-network limit is off, as for reports, and the
  limit for everyone together stands in for it.
- **One upload at a time per browser**; a second gets `429`.
- **Worker process.** A fresh process (`spawn`: no copy of the server's memory or keys) reads the
  PDF and sends each page back as it is done. At the time limit it is terminated, then killed; on
  Linux its whole process group is killed so a running Tesseract stops too. Pages already read
  are kept; the rest are listed as not processed.
- **Damaged, encrypted, empty.** Password-protected PDFs, damaged files, PDFs with no pages, and
  PDFs with no readable text or pictures each get their own message. JavaScript, forms, links and
  attachments in a PDF are never run, opened or followed.
- **Origin and session.** The upload endpoints are `POST`s, so the existing cross-site origin
  check applies, and they belong to the browser's anonymous session.
- **File name** is shown only, never used as a path: path parts and control characters are
  removed and it is cut to 120 characters.

## What is temporary and what is kept

| | Where | How long |
|---|---|---|
| The PDF | Server memory while it is read | Dropped when the response is sent; never written to disk or the database |
| Tesseract's working files | The worker's private temporary folder | Deleted when the job ends, even when it is killed; leftovers swept at startup and before each upload |
| Extracted text, OCR text, previews | Sent to this browser only | Kept in the page until it is closed; the form draft also in the browser's local storage, as before |
| Ticket for an AI draft | Server memory: fingerprints (SHA-256) of the text and pictures, not the content | 30 minutes or one use |
| Text and chosen pictures for an AI draft | Sent to the providers the person agreed to | Under the providers' terms (shown at consent); not saved by Concept Desk |
| Logs | Counts only (bytes, pages, seconds, memory, tokens) | Never the text or the file name |
| **What the person submits** | The database, with the idea (including the PDF notes) | Like any idea: until deleted, or `DATA_RETENTION_DAYS` |

## Benchmarks (12 Dec 2026, this Windows PC, Tesseract 5.4, real OCR)

Uploads sent to the running API one after another (`python -m scripts.bench_pdf --write DIR`
makes the files; `python -m scripts.bench_pdf` runs the worker alone).

| 30-page PDF | Size | Time | Worker peak | Response |
|---|---|---|---|---|
| Text only | 0.02 MB | 1.3 s | 43 MB | 58 KB |
| Scanned, OCR on every page | 0.2 MB | 36 s | 95 MB | 0.7 MB |
| Mixed: text, screenshot, chart, logo on every page | 0.05 MB | 10 s | 59 MB | 0.5 MB |
| Large photos on every page | 7.5 MB | 28 s | 91 MB | 4.5 MB |

API server: 106 MB idle, 125 MB peak during these uploads. Server plus worker stayed under about
220 MB, well inside 512 MB **on Windows**. Linux memory use differs, and Render's free instance
has a fraction of one CPU: a 30-page scan that takes 36 s here may exceed the 90 s limit there,
in which case the remaining pages are listed as not processed. Both must be measured in the
Docker image on Render before declaring compatibility (below).

## Production (Docker)

`backend/Dockerfile` installs Tesseract (`tesseract-ocr`, `tesseract-ocr-eng`), runs as an
unprivileged user and starts one Uvicorn worker. `render.yaml` is **unchanged** (Python runtime,
no Tesseract): deployed as it is, uploads work but OCR is reported as unavailable and scanned
pages and pictures are flagged. To switch to Docker in Render:

```yaml
  - type: web
    name: concept-desk-api
    runtime: docker
    rootDir: backend
    dockerfilePath: ./Dockerfile
    plan: free
    healthCheckPath: /api/health
    # envVars as in render.yaml today
```

| | State |
|---|---|
| Upload checks, limits, page-by-page reading, visuals, worker time limit and kill (Windows), temp clean-up, local draft, review UI, consent, notes field | Verified: offline tests and in the running app on Windows |
| Real OCR (Tesseract 5.4, English) on scanned pages and screenshots inside text PDFs | Verified on Windows (3 integration tests, skipped where Tesseract is missing) |
| AI drafting, picture readings, image routing, fallback to text-only | Simulated only (mocked provider responses); **not verified with a live model** |
| Docker image build, Tesseract inside it, Linux process-group kill, memory and time on Render's 512 MB free instance | **Awaiting production testing**: Docker is not installed on this PC |

Before switching production to Docker: build the image, run `python -m scripts.bench_pdf` inside
it, upload the four benchmark files to a Render preview, read `worker_peak_mb` and the instance's
memory graph, and lower `PDF_MAX_PAGES` or raise `PDF_TIMEOUT_SECONDS` if needed.

## Tests

`backend/tests/test_pdf_upload.py` (test PDFs are made by `tests/pdf_factory.py` with reportlab):
file types, size, pages, encrypted, damaged, empty, file names, origin check, mixed content and
statuses, OCR off, huge pictures, the worker's time limit and kill, temp clean-up, busy server,
daily limits (counted before parsing, refunds, network and global, behind the forward), token
reservation, nothing stored or logged, consent, one-use tickets, content matching the upload,
image routing, vision failure, every model failing, the picture limit, including skipped visuals,
validation of fields and page references, document instructions, long documents, the notes field
and the database migration. Real-OCR tests run when Tesseract is installed.
`frontend/src/pdf.test.tsx`: file checks, filling without overwriting, consent before any AI
request, refusals, and the notes field.
