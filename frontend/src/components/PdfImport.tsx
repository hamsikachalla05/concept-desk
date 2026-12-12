import { CircleAlert, FileText, LoaderCircle, Sparkles, Upload } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api, ApiError } from '../lib/api'
import type { Category, DraftField, PdfDraft, PdfUpload, PdfVisual, UploadInfo, VisualStatus } from '../lib/types'

export type DraftValues = Partial<Record<DraftField, string>> & { category?: Category }

const FIELD_LABELS: Record<DraftField, string> = {
  title: 'Idea title', description: 'Idea description', problem: 'Problem being solved', audience: 'Intended audience',
  solution: 'Proposed solution', tech_preferences: 'Technology preferences', pdf_notes: 'Notes from your PDF',
}
const ORDER: DraftField[] = ['title', 'description', 'problem', 'audience', 'solution', 'tech_preferences', 'pdf_notes']
const STATUS_LABEL: Record<VisualStatus, string> = {
  read_by_ocr: 'Text read by OCR', read_from_text_layer: 'Read from the page text', decorative_skipped: 'Skipped as decorative',
  needs_ai: 'Not interpreted yet', not_interpreted: 'Not interpreted', interpreted_by_ai: 'Described by AI', not_processed: 'Not processed',
}
const MAX_BYTES = 10 * 1024 * 1024

export function checkFile(file: File, maxBytes = MAX_BYTES): string | null {
  const isPdf = file.name.toLowerCase().endsWith('.pdf') && (file.type === 'application/pdf' || file.type === '')
  if (!isPdf) return 'Only PDF files can be uploaded (not images, Word or text files).'
  if (file.size === 0) return 'The file is empty.'
  if (file.size > maxBytes) return `The file is larger than ${Math.round(maxBytes / 1024 / 1024)} MB.`
  return null
}

/** Pictures in the order they are worth sending: likely charts and diagrams first, then the largest. */
export function rankForAi(visuals: PdfVisual[]): PdfVisual[] {
  return visuals.filter((v) => v.preview).sort((a, b) => Number(b.ai_candidate) - Number(a.ai_candidate) || b.area_pct - a.area_pct || a.page - b.page)
}

const pages = (p: number[]) => (p.length ? `p. ${p.join(', ')}` : '')

/**
 * Start from a PDF: the file is read on our server (no AI), the form is filled from it, and the
 * person reviews everything. Only if they agree is the extracted content sent to an AI model.
 * `current` is the form as it stands; `onApply` fills fields. Fields with the person's own text
 * are never overwritten without a click.
 */
export default function PdfImport({ current, onApply }: { current: DraftValues; onApply: (v: DraftValues) => void }) {
  const [info, setInfo] = useState<UploadInfo | null>(null)
  const [busy, setBusy] = useState<'reading' | 'drafting' | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [upload, setUpload] = useState<PdfUpload | null>(null)
  const [draft, setDraft] = useState<PdfDraft | null>(null)
  const [visuals, setVisuals] = useState<PdfVisual[]>([])
  const [aiNotes, setAiNotes] = useState<string[]>([])
  const [include, setInclude] = useState<string[]>([])
  const [consent, setConsent] = useState(false)
  const [applied, setApplied] = useState<DraftValues>({})
  const [kept, setKept] = useState<DraftField[]>([])
  const input = useRef<HTMLInputElement>(null)

  useEffect(() => {
    api.uploadInfo().then(setInfo).catch(() => setInfo(null))
  }, [])

  /** Fill empty fields (or ones still holding what we put there); list the ones with the person's own text. */
  function apply(d: PdfDraft, from: DraftValues) {
    const fill: DraftValues = {}
    const keep: DraftField[] = []
    for (const f of ORDER) {
      const v = d.fields[f]?.value
      if (!v) continue
      const now = (from[f] ?? '').trim()
      if (!now || now === (applied[f] ?? '').trim()) fill[f] = v
      else if (now !== v.trim()) keep.push(f)
    }
    if (d.category) fill.category = d.category
    onApply(fill)
    setApplied((a) => ({ ...a, ...fill }))
    setKept(keep)
  }

  async function choose(file: File | undefined) {
    if (!file) return
    setError(null)
    const bad = checkFile(file, info?.max_bytes)
    if (bad) {
      setError(bad)
      return
    }
    setBusy('reading')
    try {
      const out = await api.uploadPdf(file)
      setUpload(out)
      setDraft(out.draft)
      setVisuals(out.visuals)
      setAiNotes([])
      setConsent(false)
      setInclude(rankForAi(out.visuals).filter((v) => v.ai_candidate).map((v) => v.id).slice(0, info?.max_vision_images ?? 6))
      apply(out.draft, current)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'The PDF could not be read.')
    } finally {
      setBusy(null)
      if (input.current) input.current.value = ''
    }
  }

  async function draftWithAi() {
    if (!upload?.ticket || !consent || !info) return
    setBusy('drafting')
    setError(null)
    try {
      const res = await api.draftPdf({
        ticket: upload.ticket, consent: true, consent_version: info.consent_version,
        pages: upload.pages.map((p) => ({ page: p.page, text: p.text })),
        visuals: upload.visuals.map((v) => ({ id: v.id, page: v.page, kind: v.kind, ocr_text: v.ocr_text, preview: v.preview })),
        include_visuals: include,
      })
      setDraft(res.draft)
      setAiNotes(res.limitations)
      setVisuals((vs) => vs.map((v) => {
        const r = res.visuals.find((x) => x.id === v.id)
        return r ? { ...v, status: r.status, reason: r.reason, ai_reading: r.ai_reading } : v
      }))
      setUpload({ ...upload, ticket: null })
      apply(res.draft, current)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'The AI draft failed. Your local draft is unchanged.')
    } finally {
      setBusy(null)
    }
  }

  const toggle = (id: string) => setInclude((l) => (l.includes(id) ? l.filter((x) => x !== id) : [...l, id]))
  const maxPics = info?.max_vision_images ?? 6
  const sendable = rankForAi(visuals)
  const selectAll = () => setInclude(sendable.slice(0, maxPics).map((v) => v.id))
  const suggested = () => setInclude(sendable.filter((v) => v.ai_candidate).slice(0, maxPics).map((v) => v.id))
  const textProviders = info?.providers ?? []
  const imageProviders = textProviders.filter((p) => p.receives === 'text and images')

  return (
    <section className="panel flex flex-col gap-4 p-6" aria-labelledby="pdf-heading">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="pdf-heading" className="text-headline-sm">Start from a PDF <span className="note text-tertiary">optional</span></h2>
          <p className="mt-1 text-body-sm text-ink-muted">
            PDF only, up to {Math.round((info?.max_bytes ?? MAX_BYTES) / 1024 / 1024)} MB and {info?.max_pages ?? 30} pages. We fill the form
            from it; you review and edit everything before any research starts.
          </p>
        </div>
        <label className={`btn-outline cursor-pointer ${busy ? 'pointer-events-none opacity-60' : ''}`}>
          <Upload className="h-4 w-4" aria-hidden="true" /> Choose a PDF
          <input ref={input} type="file" accept="application/pdf,.pdf" className="sr-only" aria-label="Choose a PDF"
            disabled={!!busy} onChange={(e) => choose(e.target.files?.[0])} />
        </label>
      </div>

      <p className="text-body-sm text-ink-muted" role="note" aria-label="PDF privacy notice">
        <strong className="font-medium text-ink">What happens to your PDF:</strong> {info?.retention ??
          'Your PDF is read on our server and is never saved; nothing from it is stored unless you submit it in the form.'}{' '}
        Reading it uses no AI service. {info && !info.ocr_available && 'Text inside pictures and scans cannot be read on this server right now (OCR is not installed).'}
      </p>

      {busy === 'reading' && (
        <p className="flex items-center gap-2 text-body-sm" role="status">
          <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" />
          Checking the file and reading its pages, pictures and drawings on our server… scanned PDFs can take up to a minute.
        </p>
      )}
      {error && (
        <div role="alert" className="flex gap-2 rounded-lg border border-secondary/40 bg-secondary-soft p-3 text-body-sm text-secondary-ink">
          <CircleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" /><p>{error}</p>
        </div>
      )}

      {upload && draft && (
        <div className="flex flex-col gap-5 border-t border-line pt-4" aria-label="Review what was taken from your PDF">
          <p className="flex items-center gap-2 text-body-sm">
            <FileText className="h-4 w-4 text-primary" aria-hidden="true" />
            <span><strong className="font-medium">{upload.filename}</strong>: {upload.page_count} page{upload.page_count === 1 ? '' : 's'},{' '}
              {draft.method === 'ai' ? `drafted by an AI model (${draft.provider ?? 'unknown'})` : 'read on our server without AI'}.</span>
          </p>

          {[...upload.limitations, ...aiNotes, ...draft.flags, ...draft.omitted].length > 0 && (
            <div className="panel-warning rounded-lg p-3 text-body-sm" role="note" aria-label="Extraction limitations">
              <p className="font-medium">Check before you submit</p>
              <ul className="mt-1 list-disc pl-5">
                {[...upload.limitations, ...aiNotes, ...draft.flags, ...draft.omitted].map((x, i) => <li key={i}>{x}</li>)}
              </ul>
            </div>
          )}

          <div>
            <h3 className="field-label">Fields filled from the PDF</h3>
            <ul className="flex flex-col gap-2 text-body-sm">
              {ORDER.filter((f) => draft.fields[f]).map((f) => {
                const fd = draft.fields[f]!
                return (
                  <li key={f} className="rounded border border-line p-2">
                    <div className="flex flex-wrap items-baseline justify-between gap-2">
                      <span className="font-medium">{FIELD_LABELS[f]} <span className="note text-tertiary">{pages(fd.pages)}</span></span>
                      {kept.includes(f) ? (
                        <button type="button" className="btn-ghost btn-sm" onClick={() => { onApply({ [f]: fd.value }); setApplied((a) => ({ ...a, [f]: fd.value })); setKept((k) => k.filter((x) => x !== f)) }}>
                          Replace your text with this
                        </button>
                      ) : <span className="note text-primary">in the form</span>}
                    </div>
                    <p className="mt-1 line-clamp-3 whitespace-pre-line text-ink-muted">{fd.value}</p>
                    {fd.flags.map((x, i) => <p key={i} className="mt-1 text-secondary">{x}</p>)}
                    {(fd.alternatives ?? []).length > 0 && (
                      <div className="mt-1 flex flex-wrap items-center gap-1" role="group" aria-label={`Other candidates for the ${FIELD_LABELS[f].toLowerCase()}`}>
                        <span className="note text-ink-muted">Use instead:</span>
                        {fd.alternatives!.map((alt) => (
                          <button key={alt} type="button" className="btn-ghost btn-sm" onClick={() => {
                            onApply({ [f]: alt }); setApplied((a) => ({ ...a, [f]: alt })); setKept((k) => k.filter((x) => x !== f))
                            setDraft((d) => d && { ...d, fields: { ...d.fields, [f]: { ...fd, value: alt, alternatives: [fd.value, ...fd.alternatives!.filter((x) => x !== alt)] } } })
                          }}>{alt}</button>
                        ))}
                      </div>
                    )}
                  </li>
                )
              })}
            </ul>
          </div>

          {visuals.length > 0 && (
            <div>
              <h3 className="field-label">Pictures and drawings ({visuals.length})</h3>
              <p className="mb-2 text-body-sm text-ink-muted">
                Every visual is listed with what happened to it. Decorative ones are guessed by simple rules, so check the skipped ones; tick any
                you want an AI model to describe (at most {maxPics}).
              </p>
              {upload.ticket && sendable.length > 0 && (
                <div className="mb-2 flex flex-wrap items-center gap-2" role="group" aria-label="Choose pictures for the AI model">
                  <button type="button" className="btn-outline btn-sm" onClick={selectAll}>
                    {sendable.length > maxPics ? `Select the best ${maxPics}` : `Select all (${sendable.length})`}
                  </button>
                  <button type="button" className="btn-ghost btn-sm" onClick={suggested}>Only the suggested ones</button>
                  <button type="button" className="btn-ghost btn-sm" onClick={() => setInclude([])} disabled={include.length === 0}>Clear</button>
                  <span className="text-body-sm text-ink-muted" aria-live="polite">{include.length} of {maxPics} selected</span>
                  {sendable.length > maxPics && (
                    <p className="w-full text-body-sm text-ink-muted">
                      This PDF has {sendable.length} pictures but at most {maxPics} can be sent. "Select the best {maxPics}" picks likely charts and
                      diagrams first, then the largest; the others stay listed as not interpreted.
                    </p>
                  )}
                </div>
              )}
              <ul className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {visuals.map((v) => (
                  <li key={v.id} className="flex gap-3 rounded border border-line p-2 text-body-sm">
                    {v.preview ? <img src={v.preview} alt={`Visual ${v.id} on page ${v.page}`} className="h-16 w-20 shrink-0 rounded object-contain bg-surface-low" />
                      : <div className="h-16 w-20 shrink-0 rounded bg-surface-low" aria-hidden="true" />}
                    <div className="min-w-0">
                      <p className="font-medium">Page {v.page} · {v.kind === 'drawing' ? 'drawing' : v.kind === 'page_scan' ? 'scanned page' : 'picture'} · {STATUS_LABEL[v.status]}</p>
                      <p className="text-ink-muted">{v.reason}</p>
                      {v.ai_reading && <p className="mt-1">AI: {v.ai_reading}</p>}
                      {v.ocr_text && <details><summary className="cursor-pointer text-primary">Text read</summary><p className="whitespace-pre-line">{v.ocr_text}</p></details>}
                      {v.preview_note && <p className="text-ink-muted">{v.preview_note}</p>}
                      {upload.ticket && v.preview && (
                        <label className="mt-1 flex cursor-pointer items-center gap-2 rounded border border-line px-2 py-1">
                          <input type="checkbox" checked={include.includes(v.id)} onChange={() => toggle(v.id)}
                            disabled={!include.includes(v.id) && include.length >= maxPics} />
                          Send to the AI model
                        </label>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          )}

          <details>
            <summary className="cursor-pointer text-body-sm text-primary">Extracted text, page by page</summary>
            <div className="mt-2 flex max-h-80 flex-col gap-3 overflow-auto text-body-sm">
              {upload.pages.map((p) => (
                <div key={p.page}>
                  <p className="font-medium">Page {p.page} <span className="note text-tertiary">{p.kind.replace('_', ' ')}</span></p>
                  {p.notes.map((n, i) => <p key={i} className="text-ink-muted">{n}</p>)}
                  <p className="whitespace-pre-line text-ink-muted">{p.text || '(no text on this page)'}</p>
                </div>
              ))}
            </div>
          </details>

          {upload.ticket && info && textProviders.length > 0 && (
            <div className="rounded-lg border border-line p-4 text-body-sm" aria-label="Optional AI draft">
              <p className="font-medium">Optional: let an AI model draft the form and describe pictures</p>
              <p className="mt-1 text-ink-muted">
                The form above was filled without AI. If you agree, the extracted text ({upload.page_count} pages)
                {imageProviders.length > 0 ? ` and the ${include.length} ticked picture${include.length === 1 ? '' : 's'}` : ''} will be sent to:
              </p>
              <ul className="mt-1 list-disc pl-5">
                {textProviders.map((p) => (
                  <li key={p.provider}>
                    <strong className="font-medium">{p.label}</strong> ({p.receives}{p.receives === 'text only' ? ', only if the image-capable model fails' : ''}): {p.policy}{' '}
                    {p.url && <a className="link" href={p.url} target="_blank" rel="noreferrer noopener">Terms</a>}
                  </li>
                ))}
              </ul>
              {imageProviders.length === 0 && include.length > 0 && <p className="mt-1">No image-capable model is configured, so pictures will be listed as not interpreted.</p>}
              <label className="mt-3 flex items-start gap-2">
                <input type="checkbox" className="mt-1" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
                <span>I agree to send this content to the providers above. I can instead keep the local extraction and not use AI.</span>
              </label>
              <div className="mt-3 flex flex-wrap gap-2">
                <button type="button" className="btn-primary btn-sm" disabled={!consent || !!busy} onClick={draftWithAi}>
                  {busy === 'drafting' ? <><LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" /> Drafting…</> : <><Sparkles className="h-4 w-4" aria-hidden="true" /> Draft with AI</>}
                </button>
                <span className="self-center text-ink-muted">Expires in {upload.ticket_expires_minutes} minutes. Counts toward today's AI limits.</span>
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  )
}
