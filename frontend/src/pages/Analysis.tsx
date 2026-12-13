import { Bookmark, BookmarkCheck, Circle, CircleAlert, CircleCheck, FileDown, LoaderCircle, RotateCcw, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ReportView } from '../components/ReportView'
import { api, ApiError, isAbort } from '../lib/api'
import { categoryLabel, type AnalysisOut, type ProgressEvent } from '../lib/types'

const STAGES: [string, string][] = [
  ['understand', 'Reading your idea'],
  ['search', 'Searching the web, GitHub and papers'],
  ['verify', 'Checking source links'],
  ['interpret', 'Identifying products and research'],
  ['assess', 'Comparing with what was found'],
  ['synthesise', 'Writing the report'],
  ['validate', 'Checking every claim'],
]

export default function Analysis() {
  const { id = '' } = useParams()
  const nav = useNavigate()
  const [data, setData] = useState<AnalysisOut | null>(null)
  const [error, setError] = useState<{ status: number; message: string } | null>(null)
  // One action of each kind at a time. Exporting never blocks saving, re-running or deleting.
  const [busy, setBusy] = useState<Record<string, boolean>>({})
  const [actionErr, setActionErr] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)

  // Load the report, and poll while it is being researched. Everything belongs to this id: leaving the page
  // or opening another report cancels the request in flight and stops the polling, so a late answer for an
  // old report can never replace the one on screen.
  useEffect(() => {
    const ctl = new AbortController()
    let timer: number | undefined
    setData(null)
    setError(null)
    const load = async () => {
      try {
        const a = await api.get(id, ctl.signal)
        if (ctl.signal.aborted) return
        setData(a)
        setError(null)
        if (a.status === 'queued' || a.status === 'running') timer = window.setTimeout(load, 1500)
      } catch (e) {
        if (isAbort(e) || ctl.signal.aborted) return
        const err = e instanceof ApiError ? e : new ApiError(0, 'Something went wrong.')
        setError({ status: err.status, message: err.message })
        // A timeout or a busy server is retried on its own; a missing report is not.
        if (err.status === 0 || err.status === 503 || err.status === 429) timer = window.setTimeout(load, Math.max(4000, (err.retryAfter ?? 0) * 1000))
      }
    }
    load()
    return () => {
      ctl.abort()
      window.clearTimeout(timer)
    }
  }, [id, attempt])

  async function act(kind: string, fn: () => Promise<void>) {
    if (busy[kind]) return // a second click on the same button does nothing while the first runs
    setBusy((b) => ({ ...b, [kind]: true }))
    setActionErr(null)
    try {
      await fn()
    } catch (e) {
      if (!isAbort(e)) setActionErr(e instanceof ApiError ? e.message : 'That did not work. Please try again.')
    } finally {
      setBusy((b) => ({ ...b, [kind]: false }))
    }
  }
  const changing = !!(busy.rerun || busy.del)

  if (error && !data) {
    return (
      <StateCard
        title={error.status === 404 ? 'We could not find that report.' : error.status === 503 || error.status === 429 ? 'Concept Desk is busy right now.' : 'The server is out of reach.'}
        body={error.status === 404 ? 'It may have been deleted (reports are removed automatically after a while), or it belongs to another browser. Reports are linked to the browser that ran them.' : `${error.message} We'll keep trying in the background.`}
      >
        {error.status !== 404 && <button className="btn-primary" onClick={() => setAttempt((n) => n + 1)}><RotateCcw className="h-4 w-4" aria-hidden="true" /> Try again now</button>}
        <Link to="/desk" className="btn-secondary">Go to My Desk</Link>
      </StateCard>
    )
  }
  if (!data) return <div className="flex min-h-[50vh] items-center justify-center"><LoaderCircle className="h-6 w-6 animate-spin text-ink-muted" aria-label="Loading" /></div>

  if (data.status === 'queued' || data.status === 'running') return <Progress data={data} />

  if (data.status === 'failed' || !data.report) {
    return (
      <StateCard title="This research run didn't finish." body={data.error ?? 'Something went wrong while researching. No partial report was produced.'}>
        <button className="btn-primary" disabled={changing} onClick={() => act('rerun', async () => { const a = await api.rerun(data.id); nav(`/analysis/${a.id}`) })}>
          <RotateCcw className="h-4 w-4" aria-hidden="true" /> Try again
        </button>
        <Link to="/desk" className="btn-secondary">Back to My Desk</Link>
      </StateCard>
    )
  }

  const slug = data.title.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 40) || 'report'

  return (
    <>
      <ReportView
        report={data.report}
        back={{ to: '/desk', label: 'My Desk' }}
        onRerun={changing ? undefined : () => act('rerun', async () => { const a = await api.rerun(data.id); nav(`/analysis/${a.id}`) })}
        actions={
          <>
            {data.report.brief && (
              <button className="btn-secondary btn-sm" disabled={busy.pdfBrief || changing} aria-busy={busy.pdfBrief}
                onClick={() => act('pdfBrief', () => api.downloadPdf(data.id, `concept-desk-${slug}-brief.pdf`, 'brief'))}>
                {busy.pdfBrief ? <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" /> : <FileDown className="h-[18px] w-[18px] text-primary" aria-hidden="true" />} {busy.pdfBrief ? 'Preparing PDF…' : 'Quick Brief PDF'}
              </button>
            )}
            <button className="btn-secondary btn-sm" disabled={busy.pdf || changing} aria-busy={busy.pdf} onClick={() => act('pdf', () => api.downloadPdf(data.id, `concept-desk-${slug}.pdf`, 'deep'))}>
              {busy.pdf ? <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" /> : <FileDown className="h-[18px] w-[18px] text-primary" aria-hidden="true" />} {busy.pdf ? 'Preparing PDF…' : data.report.brief ? 'Deep Research PDF' : 'Export PDF'}
            </button>
            <button className="btn-secondary btn-sm" aria-pressed={data.bookmarked} disabled={busy.bm || changing}
              onClick={() => act('bm', async () => { await api.bookmark(data.idea_id, !data.bookmarked); setData({ ...data, bookmarked: !data.bookmarked }) })}>
              {data.bookmarked ? <BookmarkCheck className="h-4 w-4" aria-hidden="true" /> : <Bookmark className="h-4 w-4" aria-hidden="true" />}
              {data.bookmarked ? 'Saved' : 'Save idea'}
            </button>
            <button className="btn-ghost btn-sm" disabled={changing} onClick={() => act('rerun', async () => { const a = await api.rerun(data.id); nav(`/analysis/${a.id}`) })}>
              <RotateCcw className="h-4 w-4" aria-hidden="true" /> Research again
            </button>
            <button className="btn-ghost btn-sm hover:text-secondary-ink" disabled={changing}
              onClick={() => { if (window.confirm('Delete this report from your desk?')) act('del', async () => { await api.remove(data.id); nav('/desk') }) }}>
              <Trash2 className="h-4 w-4" aria-hidden="true" /> Delete
            </button>
            {actionErr && <p role="alert" className="w-full text-sm text-secondary">{actionErr}</p>}
          </>
        }
      />
    </>
  )
}

const STAGE_NOTES: Record<string, string> = {
  understand: 'Turning your description into search terms and a structured profile.',
  search: 'Searching available web, repository and academic sources.',
  verify: 'Checking that every link still resolves.',
  interpret: 'Sorting results into competitors, repositories and papers.',
  assess: 'Comparing your idea with each product, paper and repository found.',
  synthesise: 'Writing the report from the retrieved evidence only.',
  validate: 'Checking every claim against its cited source.',
}

function Progress({ data }: { data: AnalysisOut }) {
  const byStage = new Map<string, ProgressEvent>()
  for (const p of data.progress) byStage.set(p.stage, p)
  const doneCount = STAGES.filter(([k]) => ['done', 'skipped'].includes(byStage.get(k)?.status ?? '')).length
  return (
    <div className="mx-auto w-full max-w-3xl px-4 py-10 sm:px-6 sm:py-12">
      <div className="mb-8 flex flex-col gap-2 border-b border-line pb-6">
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-secondary" aria-hidden="true" />
          <span className="note text-secondary">{data.status === 'queued' ? 'Waiting to start' : 'Research in progress'}</span>
          <span className="text-line" aria-hidden="true">·</span>
          <span className="meta">{categoryLabel(data.category)}</span>
        </div>
        <h1 className="text-balance text-headline-lg">{data.title}</h1>
        <p className="text-pretty text-body-md text-ink-muted" aria-live="polite">
          {doneCount} of {STAGES.length} steps complete. Each step updates as sources are collected and checked.
        </p>
        <div className="mt-2 h-1 overflow-hidden rounded-full bg-surface-mid" aria-hidden="true">
          <div className="h-full rounded-full bg-primary transition-[width] duration-700" style={{ width: `${Math.max(6, (doneCount / STAGES.length) * 100)}%` }} />
        </div>
      </div>

      <section aria-label="Research steps" className="mb-10">
        <ol className="flex flex-col gap-2">
          {STAGES.map(([key, label]) => {
            const ev = byStage.get(key)
            const st = ev?.status
            const done = st === 'done' || st === 'skipped'
            const running = st === 'running'
            return (
              <li key={key} className={`flex items-start gap-4 rounded-lg p-4 ${running ? 'border-2 border-primary bg-surface-low' : 'border border-line bg-surface'}`}>
                <span className="mt-0.5 shrink-0" aria-hidden="true">
                  {done ? <CircleCheck className="h-5 w-5 fill-primary text-white" /> : running ? <LoaderCircle className="h-5 w-5 animate-spin text-secondary" /> : st === 'failed' ? <CircleAlert className="h-5 w-5 text-secondary" /> : <Circle className="h-5 w-5 text-muted" />}
                </span>
                <div className="flex flex-1 flex-col gap-1">
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <span className="text-base font-semibold leading-6 text-ink">{label}</span>
                    {running ? <span className="note text-secondary">In progress</span>
                      : <span className={`meta ${done ? 'text-primary' : ''}`}>{done ? (st === 'skipped' ? 'Skipped' : 'Completed') : st === 'failed' ? 'Failed' : 'Queued'}</span>}
                  </div>
                  <p className="text-body-sm text-ink-muted">{ev?.message ?? STAGE_NOTES[key]}</p>
                </div>
              </li>
            )
          })}
        </ol>
      </section>

      <div className="panel flex flex-col justify-between gap-4 p-6 sm:flex-row sm:items-center">
        <div className="flex flex-col gap-1">
          <span className="text-sm font-semibold text-ink">Saved automatically to My Desk</span>
          <span className="text-body-sm text-ink-muted">You can leave this page; the report will be on My Desk in this browser when it is ready.</span>
        </div>
        <Link to="/desk" className="btn-secondary btn-sm shrink-0">Go to My Desk</Link>
      </div>
    </div>
  )
}

function StateCard({ title, body, children }: { title: string; body: string; children?: React.ReactNode }) {
  return (
    <div className="mx-auto max-w-xl px-4 py-20 sm:px-6">
      <div className="panel flex flex-col items-center gap-4 px-6 py-12 text-center">
        <CircleAlert className="h-8 w-8 text-secondary" aria-hidden="true" />
        <h1 className="text-headline-md">{title}</h1>
        <p className="max-w-md text-pretty text-body-md text-ink-muted">{body}</p>
        <div className="mt-2 flex flex-wrap justify-center gap-3">{children}</div>
      </div>
    </div>
  )
}
