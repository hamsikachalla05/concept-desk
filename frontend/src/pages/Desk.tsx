import { ArrowRight, Bookmark, BookmarkCheck, Clock, FolderOpen, LoaderCircle, Search, ShieldCheck, Trash2, X } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, ApiError, ensureSession, history, isAbort } from '../lib/api'
import { categoryLabel, type AnalysisSummary } from '../lib/types'

const STATUS: Record<string, { label: string; cls: string }> = {
  queued: { label: 'Queued', cls: 'bg-surface-mid text-ink-muted' },
  running: { label: 'In progress', cls: 'bg-tertiary-soft text-tertiary-ink' },
  completed: { label: 'Completed', cls: 'bg-primary-soft text-primary' },
  failed: { label: 'Did not finish', cls: 'bg-secondary-soft text-secondary-ink' },
}

export default function Desk() {
  const [items, setItems] = useState<AnalysisSummary[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [tab, setTab] = useState<'all' | 'saved'>('all')
  const [q, setQ] = useState('')
  const [query, setQuery] = useState('')
  const [recent, setRecent] = useState<string[]>(() => history.all())
  const [retention, setRetention] = useState(180)
  const [confirming, setConfirming] = useState(false)
  const [wiping, setWiping] = useState(false)
  const [wiped, setWiped] = useState<string | null>(null)

  useEffect(() => {
    ensureSession().then((s) => {
      if (s) setRetention(s.retention_days)
    })
  }, [])

  // Only the newest request may update the list: a slow answer to an older search is cancelled.
  const inflight = useRef<AbortController | null>(null)
  const load = useCallback(async () => {
    inflight.current?.abort()
    const ctl = new AbortController()
    inflight.current = ctl
    try {
      const rows = await api.list({ q: query || undefined, bookmarked: tab === 'saved' ? true : undefined }, ctl.signal)
      if (ctl.signal.aborted) return
      setItems(rows)
      setError(null)
    } catch (e) {
      if (isAbort(e) || ctl.signal.aborted) return
      setError(e instanceof ApiError ? e.message : 'Could not load your desk.')
      setItems((xs) => xs ?? [])
    }
  }, [query, tab])

  useEffect(() => {
    load()
    return () => inflight.current?.abort()
  }, [load])

  // keep polling while something is still researching
  useEffect(() => {
    if (!items?.some((i) => i.status === 'queued' || i.status === 'running')) return
    const t = window.setTimeout(load, 2500)
    return () => window.clearTimeout(t)
  }, [items, load])

  function runSearch(term: string) {
    setQ(term)
    setQuery(term)
    if (term.trim()) {
      history.add(term)
      setRecent(history.all())
    }
  }

  async function toggle(a: AnalysisSummary) {
    const next = !a.bookmarked
    setItems((xs) => xs?.map((x) => (x.idea_id === a.idea_id ? { ...x, bookmarked: next } : x)) ?? null)
    try {
      await api.bookmark(a.idea_id, next)
      if (tab === 'saved' && !next) load()
    } catch {
      setItems((xs) => xs?.map((x) => (x.idea_id === a.idea_id ? { ...x, bookmarked: !next } : x)) ?? null)
    }
  }

  async function removeEverything() {
    setWiping(true)
    try {
      const out = await api.removeEverything()
      history.clear()
      setRecent([])
      setConfirming(false)
      setWiped(out.analyses === 1 ? 'Deleted 1 report and its idea.' : `Deleted ${out.analyses} reports and ${out.ideas} ideas.`)
      await load()
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not delete your desk.')
    } finally {
      setWiping(false)
    }
  }

  async function removeOne(a: AnalysisSummary) {
    if (!window.confirm(`Delete the report "${a.title}" from your desk? This cannot be undone.`)) return
    try {
      await api.remove(a.id)
      setItems((xs) => xs?.filter((x) => x.id !== a.id) ?? null)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not delete that report.')
    }
  }

  const all = items ?? []
  const running = all.filter((i) => i.status === 'queued' || i.status === 'running').length

  return (
    <div className="mx-auto w-full max-w-5xl px-4 py-10 sm:px-6 sm:py-12">
      <div className="flex flex-col justify-between gap-4 border-b border-line pb-6 sm:flex-row sm:items-end">
        <div>
          <p className="note-lg text-secondary">Private to this browser</p>
          <h1 className="text-headline-lg">My Desk</h1>
          <p className="mt-1 max-w-lg text-body-md text-ink-muted">
            Every report you run is kept for you on Concept Desk and linked to this browser. No account needed.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className="btn-danger btn-sm" onClick={() => { setConfirming(true); setWiped(null) }} aria-controls="wipe-confirm" aria-expanded={confirming}>
            <Trash2 className="h-4 w-4" aria-hidden="true" /> Delete everything
          </button>
          <Link to="/new" className="btn-primary btn-sm">Explore an idea <ArrowRight className="h-4 w-4" aria-hidden="true" /></Link>
        </div>
      </div>

      {confirming && (
        <div id="wipe-confirm" role="alertdialog" aria-labelledby="wipe-q" className="mt-6 rounded-xl border border-secondary/40 bg-secondary-soft p-5">
          <p id="wipe-q" className="text-body-md text-secondary-ink">
            Delete all ideas and reports on this desk, including any research still running? This cannot be undone.
          </p>
          <div className="mt-3 flex flex-wrap gap-3">
            <button type="button" className="btn-accent btn-sm" disabled={wiping} onClick={removeEverything}>
              {wiping ? <><LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" /> Deleting…</> : 'Yes, delete everything'}
            </button>
            <button type="button" className="btn-secondary btn-sm" disabled={wiping} onClick={() => setConfirming(false)}>Cancel</button>
          </div>
        </div>
      )}
      {wiped && <p role="status" className="mt-4 text-body-sm text-primary">{wiped}</p>}

      <section aria-labelledby="desk-privacy" className="panel mt-6 flex items-start gap-3 p-4">
        <ShieldCheck className="mt-0.5 h-[18px] w-[18px] shrink-0 text-primary" aria-hidden="true" />
        <div className="text-pretty text-body-sm text-ink-muted">
          <h2 id="desk-privacy" className="inline font-sans text-body-sm font-medium text-ink">How your desk is kept: </h2>
          Your ideas and reports are stored on the Concept Desk server, linked to this browser by an anonymous cookie. There is no
          account, so clearing this site's cookies, or using another browser, means you can no longer open them.
          {retention > 0 && <> Everything is deleted automatically {retention} days after it was created.</>} Other visitors cannot
          list or open your desk.
        </div>
      </section>

      <div className="mt-8 flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div role="tablist" aria-label="Filter" className="flex flex-wrap items-center gap-2">
          {(['all', 'saved'] as const).map((t) => (
            <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
              className={`rounded-full px-3.5 py-1.5 text-label-md font-medium transition-colors duration-150 ${tab === t ? 'bg-primary text-white' : 'border border-line bg-surface-low text-ink-muted hover:border-primary'}`}>
              {t === 'all' ? 'All reports' : 'Saved ideas'}
            </button>
          ))}
          {running > 0 && <span className="ml-2 inline-flex items-center gap-1.5 text-label-md text-ink-muted"><LoaderCircle className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />{running} researching</span>}
        </div>
        <form role="search" onSubmit={(e) => { e.preventDefault(); runSearch(q) }} className="relative w-full md:w-80">
          <label htmlFor="desk-search" className="sr-only">Search your ideas</label>
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" aria-hidden="true" />
          <input id="desk-search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search your ideas" className="field py-2 pl-9 pr-9" maxLength={100} />
          {q && <button type="button" aria-label="Clear search" onClick={() => runSearch('')} className="absolute right-2 top-1/2 -translate-y-1/2 rounded-full p-1 text-muted hover:text-primary"><X className="h-4 w-4" aria-hidden="true" /></button>}
        </form>
      </div>

      {recent.length > 0 && (
        <div className="mt-3 flex flex-wrap items-center gap-2 text-label-md">
          <span className="inline-flex items-center gap-1 text-ink-muted"><Clock className="h-3.5 w-3.5" aria-hidden="true" /> Recent searches:</span>
          {recent.map((r) => (
            <button key={r} onClick={() => runSearch(r)} className="rounded-full border border-line bg-surface px-2.5 py-0.5 text-ink-muted hover:border-primary hover:text-primary">{r}</button>
          ))}
          <button onClick={() => { history.clear(); setRecent([]) }} className="text-ink-muted underline hover:text-primary">clear</button>
        </div>
      )}

      {error && <p role="alert" className="mt-6 rounded-xl border border-secondary/40 bg-secondary-soft p-4 text-body-sm text-secondary-ink">{error}</p>}

      {items === null ? (
        <div className="flex justify-center py-20"><LoaderCircle className="h-6 w-6 animate-spin text-ink-muted" aria-label="Loading" /></div>
      ) : all.length === 0 ? (
        <section className="panel mt-10 flex flex-col items-center gap-4 px-6 py-16 text-center">
          <FolderOpen className="h-8 w-8 text-ink-muted" aria-hidden="true" />
          <h2 className="text-headline-sm">{query ? 'Nothing matches that search.' : tab === 'saved' ? 'No saved ideas yet.' : 'Your desk is empty'}</h2>
          <p className="max-w-md text-pretty text-body-md text-ink-muted">
            {query ? 'Try a different word from the title or description.' : tab === 'saved' ? 'Save an idea from its report and it will appear here.' : 'Submit your first idea to get a source-grounded report covering competitors, GitHub repositories, academic papers and market gaps.'}
          </p>
          {!query && <Link to="/new" className="btn-accent mt-2">Research your first idea</Link>}
          {!query && tab === 'all' && <p className="text-body-sm text-ink-muted">Or read <Link to="/example" className="link">the example report</Link>.</p>}
        </section>
      ) : (
        <section className="mt-6" aria-label="Your ideas and reports">
          <ul className="flex flex-col gap-4">
            {all.map((a) => {
              const busy = a.status === 'queued' || a.status === 'running'
              return (
                <li key={a.id}>
                  <article className="flex flex-col justify-between gap-4 rounded-xl border border-line bg-surface p-6 sm:flex-row sm:items-center">
                    <div className="flex min-w-0 flex-col gap-1.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className={`badge ${STATUS[a.status].cls}`}>{STATUS[a.status].label}</span>
                        <span className="meta">{categoryLabel(a.category)}</span>
                        <span className="text-line" aria-hidden="true">·</span>
                        <span className="meta tabular-nums">{new Date(a.created_at).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })}</span>
                      </div>
                      <h2 className="text-title-lg">{a.title}</h2>
                      <p className="line-clamp-2 text-body-sm text-ink-muted">{a.headline ?? (a.status === 'failed' ? 'This run did not finish. Open it to try again.' : 'Research in progress…')}</p>
                    </div>
                    <div className="flex shrink-0 items-center gap-1">
                      <Link to={`/analysis/${a.id}`} className="btn-secondary btn-sm mr-1" aria-label={`${busy ? 'View progress' : 'Open report'}: ${a.title}`}>
                        {busy ? 'View progress' : a.status === 'failed' ? 'Open' : 'Open report'}
                      </Link>
                      <button onClick={() => toggle(a)} aria-pressed={a.bookmarked} aria-label={a.bookmarked ? `Unsave ${a.title}` : `Save ${a.title}`}
                        className="inline-flex h-9 w-9 items-center justify-center rounded-full text-ink-muted transition-colors duration-150 hover:bg-primary-soft hover:text-primary">
                        {a.bookmarked ? <BookmarkCheck className="h-[18px] w-[18px] fill-primary-soft text-primary" aria-hidden="true" /> : <Bookmark className="h-[18px] w-[18px]" aria-hidden="true" />}
                      </button>
                      <button onClick={() => removeOne(a)} aria-label={`Delete report: ${a.title}`} className="btn-icon">
                        <Trash2 className="h-[18px] w-[18px]" aria-hidden="true" />
                      </button>
                    </div>
                  </article>
                </li>
              )
            })}
          </ul>
        </section>
      )}
    </div>
  )
}
