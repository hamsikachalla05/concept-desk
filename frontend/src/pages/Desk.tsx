import { ArrowRight, Bookmark, BookmarkCheck, Clock, LoaderCircle, Search, ShieldCheck, Trash2, X } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { PressedFlower, Sparkle } from '../components/Botanicals'
import { api, ApiError, ensureSession, history } from '../lib/api'
import { categoryLabel, type AnalysisSummary } from '../lib/types'

const STATUS: Record<string, { label: string; cls: string }> = {
  queued: { label: 'Queued', cls: 'bg-chalk/60 text-moss' },
  running: { label: 'Researching', cls: 'bg-sage/15 text-[#6b5f22]' },
  completed: { label: 'Report ready', cls: 'bg-olive/12 text-olive' },
  failed: { label: 'Did not finish', cls: 'bg-clay/15 text-clay' },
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

  const load = useCallback(async () => {
    try {
      const rows = await api.list({ q: query || undefined, bookmarked: tab === 'saved' ? true : undefined })
      setItems(rows)
      setError(null)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not load your desk.')
      setItems([])
    }
  }, [query, tab])

  useEffect(() => {
    load()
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

  const all = items ?? []
  const running = all.filter((i) => i.status === 'queued' || i.status === 'running').length

  return (
    <div className="mx-auto max-w-6xl px-5 pt-10 sm:px-8 sm:pt-14">
      <div className="flex flex-wrap items-end justify-between gap-6">
        <div>
          <p className="eyebrow">My desk</p>
          <h1 className="mt-2 text-5xl leading-tight sm:text-6xl">Your ideas, kept.</h1>
          <p className="mt-2 max-w-lg text-bark">
            Every report you run is kept for you on Concept Desk and linked to this browser. <span className="hand text-lg">no account needed</span>
          </p>
        </div>
        <Link to="/new" className="btn-primary">New idea <ArrowRight className="h-4 w-4" aria-hidden="true" /></Link>
      </div>

      <div className="mt-10 flex flex-col gap-4 border-b border-sand/70 pb-4 md:flex-row md:items-center md:justify-between">
        <div role="tablist" aria-label="Filter" className="flex gap-1">
          {(['all', 'saved'] as const).map((t) => (
            <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
              className={`rounded-[2px] px-3.5 py-1.5 text-sm transition-colors ${tab === t ? 'bg-oxblood text-ivory' : 'text-olive hover:bg-chalk/40 hover:text-oxblood'}`}>
              {t === 'all' ? 'All analyses' : 'Saved ideas'}
            </button>
          ))}
          {running > 0 && <span className="ml-3 inline-flex items-center gap-1.5 text-xs text-olive"><LoaderCircle className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />{running} researching</span>}
        </div>
        <form role="search" onSubmit={(e) => { e.preventDefault(); runSearch(q) }} className="relative w-full md:w-80">
          <label htmlFor="desk-search" className="sr-only">Search your ideas</label>
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-taupe" aria-hidden="true" />
          <input id="desk-search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search your ideas" className="field py-2 pl-9 pr-8" maxLength={100} />
          {q && <button type="button" aria-label="Clear search" onClick={() => runSearch('')} className="absolute right-2 top-1/2 -translate-y-1/2 p-1 text-taupe hover:text-oxblood"><X className="h-4 w-4" /></button>}
        </form>
      </div>

      {recent.length > 0 && (
        <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
          <span className="inline-flex items-center gap-1 text-olive"><Clock className="h-3.5 w-3.5" aria-hidden="true" /> Recent searches:</span>
          {recent.map((r) => (
            <button key={r} onClick={() => runSearch(r)} className="rounded-[2px] border border-sand bg-paper px-2 py-0.5 text-moss hover:border-clay hover:text-oxblood">{r}</button>
          ))}
          <button onClick={() => { history.clear(); setRecent([]) }} className="text-taupe underline hover:text-oxblood">clear</button>
        </div>
      )}

      {error && <p role="alert" className="mt-6 rounded-[3px] border border-clay/50 bg-clay/10 p-4 text-sm text-oxblood">{error}</p>}

      {items === null ? (
        <div className="flex justify-center py-20"><LoaderCircle className="h-6 w-6 animate-spin text-olive" aria-label="Loading" /></div>
      ) : all.length === 0 ? (
        <div className="py-16 text-center">
          <PressedFlower className="mx-auto h-32 w-32" />
          <h2 className="mt-4 text-3xl">{query ? 'Nothing matches that search.' : tab === 'saved' ? 'No saved ideas yet.' : 'Your desk is clear.'}</h2>
          <p className="mx-auto mt-2 max-w-sm text-bark">
            {query ? 'Try a different word from the title or description.' : tab === 'saved' ? 'Save an idea from its report and it will wait for you here.' : 'Write down the idea you keep coming back to, and we will go and look.'}
          </p>
          {!query && <Link to="/new" className="btn-primary mt-6">Explore an idea</Link>}
          {!query && tab === 'all' && <p className="mt-4 text-sm text-olive">Or have a look at <Link to="/example" className="link">an example report</Link>.</p>}
        </div>
      ) : (
        <ul className="mt-8 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {all.map((a, i) => (
            <li key={a.id} className="card group relative flex flex-col p-5 transition-shadow hover:shadow-[var(--shadow-lift)]" style={{ animation: `fade-up .4s ease-out ${i * 0.04}s both` }}>
              <div className="flex items-start justify-between gap-3">
                <span className={`rounded-[2px] px-2 py-0.5 text-[0.7rem] font-medium uppercase tracking-wider ${STATUS[a.status].cls}`}>{STATUS[a.status].label}</span>
                <button onClick={() => toggle(a)} aria-pressed={a.bookmarked} aria-label={a.bookmarked ? `Unsave ${a.title}` : `Save ${a.title}`}
                  className="relative z-10 -m-1 p-1 text-taupe hover:text-oxblood">
                  {a.bookmarked ? <BookmarkCheck className="h-5 w-5 fill-powder/50 text-oxblood" /> : <Bookmark className="h-5 w-5" />}
                </button>
              </div>
              <h2 className="mt-3 text-2xl leading-snug">
                <Link to={`/analysis/${a.id}`} className="after:absolute after:inset-0 hover:text-clay">{a.title}</Link>
              </h2>
              <p className="mt-2 line-clamp-3 flex-1 text-sm text-bark">{a.headline ?? (a.status === 'failed' ? 'This run did not finish. Open it to try again.' : 'Research in progress…')}</p>
              <div className="mt-4 flex items-center justify-between border-t border-sand/50 pt-3 text-xs text-olive">
                <span>{categoryLabel(a.category)}</span>
                <span>{new Date(a.created_at).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })}</span>
              </div>
            </li>
          ))}
        </ul>
      )}
      <section aria-labelledby="desk-privacy" className="mx-auto mt-14 max-w-2xl rounded-[3px] border border-sand bg-paper p-5 text-sm text-bark">
        <h2 id="desk-privacy" className="flex items-center gap-2 font-sans text-sm font-medium text-oxblood">
          <ShieldCheck className="h-4 w-4" aria-hidden="true" /> How your desk is kept
        </h2>
        <p className="mt-2">
          Your ideas and reports are stored on the Concept Desk server, linked to this browser by an anonymous cookie. There is no
          account, so clearing this site's cookies, or using another browser, means you can no longer open them.
          {retention > 0 && <> Everything is deleted automatically {retention} days after it was created.</>}
        </p>
        {wiped && <p role="status" className="mt-3 text-olive">{wiped}</p>}
        {!confirming ? (
          <button type="button" className="btn-ghost mt-3 text-clay hover:text-oxblood" onClick={() => { setConfirming(true); setWiped(null) }}>
            <Trash2 className="h-4 w-4" aria-hidden="true" /> Delete everything on this desk
          </button>
        ) : (
          <div role="alertdialog" aria-labelledby="wipe-q" className="mt-3 rounded-[3px] border border-clay/50 bg-clay/10 p-4">
            <p id="wipe-q" className="text-oxblood">
              Delete all ideas and reports on this desk, including any research still running? This cannot be undone.
            </p>
            <div className="mt-3 flex gap-3">
              <button type="button" className="btn-primary" disabled={wiping} onClick={removeEverything}>
                {wiping ? <><LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" /> Deleting…</> : 'Yes, delete everything'}
              </button>
              <button type="button" className="btn-ghost" disabled={wiping} onClick={() => setConfirming(false)}>Cancel</button>
            </div>
          </div>
        )}
      </section>
      <p className="mt-6 text-center text-xs text-olive"><Sparkle className="mr-1 inline h-2.5 w-2.5 text-powder" />Your desk is private to this browser: other visitors cannot list or open it.</p>
    </div>
  )
}
