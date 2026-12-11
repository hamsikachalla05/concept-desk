import { Bookmark, BookmarkCheck, Check, CircleAlert, FileDown, LoaderCircle, RotateCcw, Trash2 } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { PressedFlower, SeedPacket } from '../components/Botanicals'
import { ReportView } from '../components/ReportView'
import { api, ApiError } from '../lib/api'
import type { AnalysisOut, ProgressEvent } from '../lib/types'

const STAGES: [string, string][] = [
  ['understand', 'Reading your idea'],
  ['search', 'Searching the web, GitHub and papers'],
  ['verify', 'Checking source links'],
  ['interpret', 'Identifying products and research'],
  ['assess', 'Assessing feasibility and scoring'],
  ['synthesise', 'Writing the report'],
  ['validate', 'Checking every claim'],
]

export default function Analysis() {
  const { id = '' } = useParams()
  const nav = useNavigate()
  const [data, setData] = useState<AnalysisOut | null>(null)
  const [error, setError] = useState<{ status: number; message: string } | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [actionErr, setActionErr] = useState<string | null>(null)
  const timer = useRef<number | undefined>(undefined)

  const load = useCallback(async () => {
    try {
      const a = await api.get(id)
      setData(a)
      setError(null)
      if (a.status === 'queued' || a.status === 'running') timer.current = window.setTimeout(load, 1200)
    } catch (e) {
      const err = e instanceof ApiError ? e : new ApiError(0, 'Something went wrong.')
      setError({ status: err.status, message: err.message })
      if (err.status === 0) timer.current = window.setTimeout(load, 4000)
    }
  }, [id])

  useEffect(() => {
    setData(null)
    load()
    return () => window.clearTimeout(timer.current)
  }, [load])

  async function act(kind: string, fn: () => Promise<void>) {
    setBusy(kind)
    setActionErr(null)
    try {
      await fn()
    } catch (e) {
      setActionErr(e instanceof ApiError ? e.message : 'That did not work. Please try again.')
    } finally {
      setBusy(null)
    }
  }

  if (error && !data) {
    return (
      <StateCard
        title={error.status === 404 ? 'We could not find that report.' : 'The desk is out of reach.'}
        body={error.status === 404 ? 'It may have been deleted (reports are removed automatically after a while), or it belongs to another browser. Reports are linked to the browser that ran them.' : error.message}
      >
        <Link to="/desk" className="btn-secondary">Go to my desk</Link>
      </StateCard>
    )
  }
  if (!data) return <div className="flex min-h-[50vh] items-center justify-center"><LoaderCircle className="h-6 w-6 animate-spin text-olive" aria-label="Loading" /></div>

  if (data.status === 'queued' || data.status === 'running') return <Progress data={data} />

  if (data.status === 'failed' || !data.report) {
    return (
      <StateCard title="This research run didn't finish." body={data.error ?? 'Something went wrong while researching. No partial report was produced.'}>
        <button className="btn-primary" disabled={!!busy} onClick={() => act('rerun', async () => { const a = await api.rerun(data.id); nav(`/analysis/${a.id}`) })}>
          <RotateCcw className="h-4 w-4" aria-hidden="true" /> Try again
        </button>
        <Link to="/desk" className="btn-secondary">Back to my desk</Link>
      </StateCard>
    )
  }

  const slug = data.title.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 40) || 'report'

  return (
    <>
      <ReportView
        report={data.report}
        actions={
          <>
            <button className="btn-primary" disabled={!!busy} onClick={() => act('pdf', () => api.downloadPdf(data.id, `concept-desk-${slug}.pdf`))}>
              {busy === 'pdf' ? <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" /> : <FileDown className="h-4 w-4" aria-hidden="true" />} Download PDF
            </button>
            <button className="btn-secondary" aria-pressed={data.bookmarked} disabled={!!busy}
              onClick={() => act('bm', async () => { await api.bookmark(data.idea_id, !data.bookmarked); setData({ ...data, bookmarked: !data.bookmarked }) })}>
              {data.bookmarked ? <BookmarkCheck className="h-4 w-4" aria-hidden="true" /> : <Bookmark className="h-4 w-4" aria-hidden="true" />}
              {data.bookmarked ? 'Saved to desk' : 'Save idea'}
            </button>
            <button className="btn-ghost" disabled={!!busy} onClick={() => act('rerun', async () => { const a = await api.rerun(data.id); nav(`/analysis/${a.id}`) })}>
              <RotateCcw className="h-4 w-4" aria-hidden="true" /> Research again
            </button>
            <button className="btn-ghost" disabled={!!busy}
              onClick={() => { if (window.confirm('Delete this report from your desk?')) act('del', async () => { await api.remove(data.id); nav('/desk') }) }}>
              <Trash2 className="h-4 w-4" aria-hidden="true" /> Delete
            </button>
            {actionErr && <p role="alert" className="w-full text-sm text-clay">{actionErr}</p>}
          </>
        }
      />
    </>
  )
}

function Progress({ data }: { data: AnalysisOut }) {
  const byStage = new Map<string, ProgressEvent>()
  for (const p of data.progress) byStage.set(p.stage, p)
  const doneCount = STAGES.filter(([k]) => ['done', 'skipped'].includes(byStage.get(k)?.status ?? '')).length
  return (
    <div className="mx-auto max-w-3xl px-5 py-14 sm:px-8">
      <div className="card grid gap-8 p-7 sm:grid-cols-[8rem_1fr] sm:p-10">
        <SeedPacket className="mx-auto h-36 w-auto" />
        <div>
          <p className="eyebrow">Researching</p>
          <h1 className="mt-1 text-4xl leading-tight">{data.title}</h1>
          <p className="mt-2 text-sm text-olive" aria-live="polite">
            {doneCount} of {STAGES.length} steps complete. You can leave this page; the report will be on your desk.
          </p>
          <div className="mt-4 h-1 overflow-hidden rounded-full bg-chalk/60" aria-hidden="true">
            <div className="h-full rounded-full bg-clay transition-[width] duration-700" style={{ width: `${Math.max(6, (doneCount / STAGES.length) * 100)}%` }} />
          </div>
          <ol className="mt-6 space-y-2.5">
            {STAGES.map(([key, label]) => {
              const ev = byStage.get(key)
              const st = ev?.status
              return (
                <li key={key} className="flex items-start gap-3 text-sm">
                  <span className="mt-0.5 flex h-5 w-5 items-center justify-center" aria-hidden="true">
                    {st === 'done' || st === 'skipped' ? <Check className="h-4 w-4 text-olive" /> : st === 'running' ? <LoaderCircle className="h-4 w-4 animate-spin text-clay" /> : <span className="h-1.5 w-1.5 rounded-full bg-chalk" />}
                  </span>
                  <span>
                    <span className={st ? 'text-moss' : 'text-taupe'}>{label}</span>
                    {ev && <span className="block text-xs text-olive">{ev.message}</span>}
                  </span>
                </li>
              )
            })}
          </ol>
        </div>
      </div>
    </div>
  )
}

function StateCard({ title, body, children }: { title: string; body: string; children?: React.ReactNode }) {
  return (
    <div className="mx-auto max-w-xl px-5 py-20 text-center sm:px-8">
      <PressedFlower className="mx-auto h-28 w-28" />
      <h1 className="mt-5 text-4xl leading-tight">{title}</h1>
      <p className="mt-3 flex items-start justify-center gap-2 text-bark"><CircleAlert className="mt-1 h-4 w-4 shrink-0 text-clay" aria-hidden="true" />{body}</p>
      <div className="mt-7 flex flex-wrap justify-center gap-3">{children}</div>
    </div>
  )
}
