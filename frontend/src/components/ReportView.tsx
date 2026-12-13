import {
  ArrowLeft,
  BookOpen,
  Check,
  ChevronDown,
  CircleAlert,
  Code2,
  FlaskConical,
  FolderGit2,
  Minus,
  RotateCcw,
  Star,
} from 'lucide-react'
import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import type { CriterionResult, QualitativeSection, Report, Score, Source } from '../lib/types'
import { categoryLabel } from '../lib/types'
import { SectionCard } from './Assessment'
import { QuickBrief } from './QuickBrief'
import { Cites, ClaimList, ConfidenceDots, ExtLink, LabelBadge, LabelLegend, SourcesContext } from './Evidence'

export const SECTIONS = [
  ['findings', 'Key findings'],
  ['overview', 'Idea and problem overview'],
  ['landscape', 'Competitive landscape'],
  ['originality', 'Originality and opportunities'],
  ['feasibility', 'Feasibility'],
  ['plan', 'Action plan'],
  ['library', 'Research library and sources'],
] as const

function Section({ id, n, title, children, aside }: { id: string; n?: number; title: string; children: ReactNode; aside?: ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-h`} className="scroll-mt-24 border-t border-line py-10 first:border-t-0">
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <h2 id={`${id}-h`} className="text-headline-md">
          {n !== undefined && <span className="text-secondary">{n}. </span>}
          {title}
        </h2>
        {aside}
      </div>
      {children}
    </section>
  )
}

/** A part inside one of the seven sections: a heading and its content, nothing more. */
function Sub({ id, title, children, aside }: { id: string; title: string; children: ReactNode; aside?: ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-h`} className="scroll-mt-24 pt-6 first:pt-0">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <h3 id={`${id}-h`} className="text-headline-sm">{title}</h3>
        {aside}
      </div>
      {children}
    </section>
  )
}

function Details({ summary, children }: { summary: string; children: ReactNode }) {
  return (
    <details className="group mt-3 rounded-lg border border-line bg-surface-low">
      <summary className="flex cursor-pointer list-none items-center gap-2 rounded-lg px-3.5 py-2.5 text-body-sm font-medium text-ink-muted hover:text-primary">
        <ChevronDown className="h-4 w-4 transition-transform group-open:rotate-180" aria-hidden="true" />
        {summary}
      </summary>
      <div className="border-t border-line px-3.5 py-3 text-body-sm">{children}</div>
    </details>
  )
}

function Pill({ children, tone = 'sand' }: { children: ReactNode; tone?: 'sand' | 'clay' | 'sage' | 'plum' | 'oxblood' }) {
  const t = {
    sand: 'bg-surface-mid text-ink-muted',
    clay: 'bg-secondary-soft text-secondary-ink',
    sage: 'bg-tertiary-soft text-tertiary-ink',
    plum: 'bg-warning-soft text-warning-ink',
    oxblood: 'bg-primary-soft text-primary',
  }[tone]
  return <span className={`badge whitespace-nowrap ${t}`}>{children}</span>
}

const levelTone = (l: string) => (l === 'high' ? 'clay' : l === 'moderate' ? 'sage' : 'sand') as 'clay' | 'sage' | 'sand'

/* ───────────────────────── score chart: one series, magnitude → single hue bars ───────────────────────── */

function ScoreBars({ scores }: { scores: Score[] }) {
  const [hover, setHover] = useState<string | null>(null)
  return (
    <figure aria-label="Score overview">
      <ul className="space-y-3.5">
        {scores.map((s) => (
          <li key={s.key} onMouseEnter={() => setHover(s.key)} onMouseLeave={() => setHover(null)} className="relative">
            <div className="mb-1 flex items-baseline justify-between gap-3 text-sm">
              <span className="text-ink-muted">{s.name}</span>
              {s.value === null ? (
                <span className="badge bg-warning-soft text-warning-ink">{s.state === 'withheld' ? 'Withheld' : 'Insufficient evidence'}</span>
              ) : (
                <span className="tabular-nums text-ink">
                  <span className="font-display text-xl text-primary">{s.value}</span>
                  <span className="text-ink-muted">/100 · {s.band}{s.state === 'provisional' ? ' · provisional' : ''}</span>
                </span>
              )}
            </div>
            <div className="h-2.5 w-full overflow-hidden rounded-full bg-surface-mid/60" role="img"
              aria-label={s.value === null ? `${s.name}: not scored, insufficient evidence` : `${s.name}: ${s.value} out of 100, ${s.band}`}
              style={s.value === null ? { backgroundImage: 'repeating-linear-gradient(135deg, rgb(180 83 9 / .25) 0 4px, transparent 4px 8px)' } : undefined}>
              {s.value !== null && (
                <div
                  className="h-full rounded-full bg-primary transition-[width] duration-700"
                  style={{ width: `${Math.max(2, s.value)}%`, opacity: hover && hover !== s.key ? 0.45 : 1 }}
                />
              )}
            </div>
            {(s.variants ?? []).filter((v) => v.key === 'proposed').map((v) => (
              <p key={v.key} className="mt-1 text-xs text-ink-muted">
                {v.label}: {v.value === null ? 'withheld' : <><span className="tabular-nums text-ink">{v.value}</span>/100</>}
              </p>
            ))}
            {hover === s.key && (
              <div role="tooltip" className="absolute right-0 top-full z-20 mt-1 w-64 rounded-lg border border-line bg-surface p-3 text-xs text-ink-muted shadow-[var(--shadow-lift)]">
                {s.explanation}
                <div className="mt-1.5"><ConfidenceDots level={s.confidence} /></div>
              </div>
            )}
          </li>
        ))}
      </ul>
      <figcaption className="mt-4 text-xs text-ink-muted">
        {scores.some((s) => s.engine === 'v2')
          ? 'Each dimension is separate: there is no overall score. Similarity: higher means more like existing work. Ratings are an unvalidated heuristic over the sources retrieved, not a probability or a prediction of success.'
          : 'Transparent heuristics over the sources retrieved. Not probabilities, and not a prediction of success.'}
      </figcaption>
    </figure>
  )
}

const STATE_TEXT = {
  scored: 'scored',
  provisional: 'provisional: limited evidence',
  withheld: 'withheld: not enough evidence',
} as const

const STATUS_TEXT = { supported: 'from sources', submission_only: 'from your submission only', insufficient: 'insufficient evidence' } as const

function CriterionRow({ c, proposed }: { c: CriterionResult; proposed?: CriterionResult }) {
  return (
    <li className="border-t border-line/70 py-2.5 first:border-t-0">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="font-medium text-ink">
          {c.name} <span className="font-normal text-ink-muted">({Math.round(c.weight * 100)}%{c.essential ? ', essential' : ''})</span>
        </span>
        <span className="tabular-nums text-ink">
          {c.applicable === false ? <span className="text-ink-muted">not part of this idea</span>
            : c.rating === null ? <span className="text-warning-ink">not rated</span> : <><strong>{c.rating}</strong><span className="text-ink-muted">/4</span></>}
        </span>
      </div>
      {c.role && c.applicable !== false && <p className="text-xs text-secondary-ink">Counts as: {c.role}</p>}
      {proposed && proposed.applicable !== false && (
        <p className="text-xs text-ink-muted">
          If the proposal's claims hold: {proposed.rating === null ? 'not rated' : <><strong className="text-ink">{proposed.rating}</strong>/4</>}
        </p>
      )}
      <p className="text-xs text-ink-muted">
        {c.applicable === false ? 'the idea makes no contribution of this kind, so this axis is left out' : STATUS_TEXT[c.status]}
        {c.benefit === 'proposed' ? ' · proposed benefit, not yet demonstrated' : c.benefit === 'demonstrated' ? ' · demonstrated benefit' : ''}
      </p>
      {c.anchor && <p className="mt-1 text-xs italic text-ink-muted">Level {c.rating}: {c.anchor}</p>}
      {c.reasoning && <p className="mt-1 text-xs text-ink">{c.reasoning}</p>}
      {c.evidence.length > 0 && (
        <ul className="mt-1 space-y-0.5 text-xs text-ink-muted">
          {c.evidence.map((e) => (
            <li key={e.source_id}>
              <Cites ids={[e.source_id]} /> source {e.exists}
              {e.quote ? (e.quote_checked ? <> · quote found in the source: “{e.quote}”</> : ' · quoted words not found in the source') : ' · claim not checked against a quote'}
            </li>
          ))}
        </ul>
      )}
      {c.contradicted_by.length > 0 && <p className="mt-1 text-xs text-warning-ink">Contradicted by <Cites ids={c.contradicted_by} /></p>}
      {c.adjustments.map((a) => <p key={a} className="mt-1 text-xs text-secondary-ink">Adjusted: {a}</p>)}
    </li>
  )
}

function ScoreMethodV2({ s }: { s: Score }) {
  const state = s.state ?? 'withheld'
  return (
    <div className={`p-5 ${state === 'withheld' ? 'panel-warning' : 'card'}`}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-title-lg">{s.name}</h3>
        {s.value === null ? (
          <span className="text-body-sm text-warning-ink">withheld</span>
        ) : (
          <span className="font-display text-2xl text-primary">
            {s.value}
            <span className="font-sans text-sm font-normal text-ink-muted">/100</span>
          </span>
        )}
      </div>
      <div className="mt-1 flex flex-wrap items-center gap-3">
        <Pill tone={state === 'scored' ? 'sand' : 'plum'}>{STATE_TEXT[state]}</Pill>
        {s.value !== null && <Pill tone="sand">{s.band}</Pill>}
        <ConfidenceDots level={s.confidence} />
      </div>
      {s.higher_is && <p className="mt-2 text-xs text-ink-muted">Higher means {s.higher_is}.</p>}
      <p className="mt-3 text-sm text-ink">{s.explanation}</p>
      {s.next_action && <p className="mt-2 text-sm"><span className="font-medium text-primary">Next: </span>{s.next_action}</p>}
      {(s.notes ?? []).length > 0 && (
        <ul className="mt-2 space-y-1 text-xs text-ink">{s.notes!.map((n) => <li key={n}>{n}</li>)}</ul>
      )}
      {(s.variants ?? []).map((v) => (
        <p key={v.key} className="mt-2 text-sm text-ink-muted">
          {v.label}: {v.value === null ? 'withheld' : <><strong className="text-ink">{v.value}</strong>/100</>} ({v.state})
        </p>
      ))}
      {(s.limitations ?? []).length > 0 && (
        <ul className="mt-2 list-disc pl-5 text-xs text-ink-muted">{s.limitations!.map((l) => <li key={l}>{l}</li>)}</ul>
      )}
      <Details summary="Criteria, ratings and evidence">
        {s.rubric && <p className="eyebrow mb-1">{s.rubric}{s.coverage != null ? ` · ${Math.round(s.coverage * 100)}% of the weight rated` : ''}</p>}
        <ul className="mb-3">
          {(s.criteria_detail ?? []).map((c) => (
            <CriterionRow key={c.key} c={c}
              proposed={(s.variants ?? []).find((v) => v.key === 'proposed')?.criteria_detail.find((p) => p.key === c.key)} />
          ))}
        </ul>
        <p className="eyebrow mb-1">Formula</p>
        <p className="mb-3 font-mono text-xs text-ink">{s.method}</p>
        <p className="eyebrow mb-1">Confidence ({s.confidence})</p>
        <dl className="mb-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-xs">
          {Object.entries(s.confidence_parts ?? {}).map(([k, v]) => (
            <div key={k} className="contents">
              <dt className="text-ink-muted">{k.replace(/_/g, ' ')}</dt>
              <dd className="font-mono text-ink">{Math.round(v * 100)}%</dd>
            </div>
          ))}
        </dl>
        {(s.confidence_caps ?? []).map((c) => <p key={c} className="text-xs text-warning-ink">Capped: {c}</p>)}
        <p className="mt-2 text-xs italic text-ink-muted">{s.disclaimer}</p>
      </Details>
    </div>
  )
}

function ScoreMethod({ s }: { s: Score }) {
  if (s.engine === 'v2') return <ScoreMethodV2 s={s} />
  return (
    <div className={`p-5 ${s.value === null ? 'panel-warning' : 'card'}`}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-title-lg">{s.name}</h3>
        {s.value === null ? (
          <span className="text-body-sm text-warning-ink">not scored</span>
        ) : (
          <span className="font-display text-2xl text-primary">
            {s.value}
            <span className="font-sans text-sm font-normal text-ink-muted">/100</span>
          </span>
        )}
      </div>
      <div className="mt-1 flex flex-wrap items-center gap-3">
        <Pill tone={s.value === null ? 'plum' : 'sand'}>{s.value === null ? 'insufficient evidence' : s.band}</Pill>
        <ConfidenceDots level={s.confidence} />
      </div>
      <p className="mt-3 text-sm text-ink">{s.explanation}</p>
      <Details summary="How this was calculated">
        <p className="eyebrow mb-1">Criteria</p>
        <ul className="mb-3 list-disc pl-5 text-ink-muted">
          {s.criteria.map((c) => <li key={c}>{c}</li>)}
        </ul>
        <p className="eyebrow mb-1">Formula</p>
        <p className="mb-3 font-mono text-xs text-ink">{s.method}</p>
        <p className="eyebrow mb-1">Inputs</p>
        <dl className="mb-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-xs">
          {Object.entries(s.inputs).map(([k, v]) => (
            <div key={k} className="contents">
              <dt className="text-ink-muted">{k.replace(/_/g, ' ')}</dt>
              <dd className="font-mono text-ink">{Array.isArray(v) ? v.join(', ') || 'none' : String(v)}</dd>
            </div>
          ))}
        </dl>
        {s.source_ids.length > 0 && (
          <p className="text-xs text-ink-muted">Evidence read: <Cites ids={s.source_ids} /></p>
        )}
        <p className="mt-2 text-xs italic text-ink-muted">{s.disclaimer}</p>
      </Details>
    </div>
  )
}

/* ───────────────────────── main report ───────────────────────── */

function useActiveSection(key: string): string {
  const [active, setActive] = useState<string>(SECTIONS[0][0])
  useEffect(() => {
    if (typeof IntersectionObserver === 'undefined') return
    const io = new IntersectionObserver(
      (entries) => {
        const seen = entries.filter((e) => e.isIntersecting).sort((x, y) => x.boundingClientRect.top - y.boundingClientRect.top)
        if (seen[0]) setActive(seen[0].target.id)
      },
      { rootMargin: '-80px 0px -65% 0px' },
    )
    for (const [id] of SECTIONS) {
      const el = document.getElementById(id)
      if (el) io.observe(el)
    }
    return () => io.disconnect()
  }, [key])
  return active
}

function ReadingProgress() {
  const [pct, setPct] = useState(0)
  useEffect(() => {
    const on = () => {
      const h = document.documentElement.scrollHeight - window.innerHeight
      setPct(h > 0 ? Math.min(100, Math.max(0, (window.scrollY / h) * 100)) : 100)
    }
    on()
    window.addEventListener('scroll', on, { passive: true })
    return () => window.removeEventListener('scroll', on)
  }, [])
  return <div className="no-print fixed left-0 top-0 z-50 h-0.5 bg-primary transition-[width] duration-150 ease-out" style={{ width: `${pct}%` }} aria-hidden="true" />
}

type SectionId = (typeof SECTIONS)[number][0]

/** The server marks a saved report made with an earlier scoring method with this notice (backend/app/report/notices.py). */
export const OUTDATED_NOTICE = 'This report was made with an earlier method'

export type ReportViewMode = 'brief' | 'deep'

export function ReportView({ report, actions, back, onRerun, view: controlled, onView }: {
  report: Report
  actions?: ReactNode
  back?: { to: string; label: string }
  onRerun?: () => void
  /** Quick Brief or Deep Research. Both come from the same saved report: switching fetches nothing. */
  view?: ReportViewMode
  onView?: (v: ReportViewMode) => void
}) {
  const [own, setOwn] = useState<ReportViewMode>('brief')  // Quick Brief opens first; Deep Research is one tab away
  const hasBrief = !!report.brief
  const view: ReportViewMode = hasBrief ? (controlled ?? own) : 'deep'
  const setView = (v: ReportViewMode) => {
    setOwn(v)
    onView?.(v)
  }
  // Start at the top when a report opens (also when a running one finishes) and after each switch of view.
  useEffect(() => {
    window.scrollTo?.({ top: 0, left: 0, behavior: 'instant' as ScrollBehavior })
  }, [report.generated_at, view])
  const outdated = report.limitations.notes.some((n) => n.startsWith(OUTDATED_NOTICE))
  const sources = useMemo(() => new Map<string, Source>(report.sources.map((s) => [s.id, s])), [report.sources])
  const { idea, profile } = report
  const gen = new Date(report.generated_at)
  const lim = report.limitations
  const searchedProviders = lim.providers.filter((p) => p.available && p.queries_ok > 0).length
  const active = useActiveSection(view)
  const tocLabel = (id: SectionId, label: string) => `${SECTIONS.findIndex(([x]) => x === id) + 1}. ${label}`
  const hasSections = (report.sections?.length ?? 0) > 0
  const q = Object.fromEntries((report.sections ?? []).map((x) => [x.key, x])) as Partial<Record<string, QualitativeSection>>
  // The final assessment repeats some summary lines word for word; show each line once.
  const said = new Set(report.executive_summary.map((c) => c.text.trim().toLowerCase()))
  const finalOnly = report.final_assessment.filter((c) => !said.has(c.text.trim().toLowerCase()))

  return (
    <SourcesContext.Provider value={sources}>
      <ReadingProgress />
      <article className="mx-auto w-full max-w-6xl px-4 pb-8 sm:px-6">
        {report.is_demo && (
          <div role="note" className="mt-6 flex items-start gap-3 rounded-lg bg-tertiary px-4 py-3 text-body-sm text-white">
            <CircleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <p>
              <strong className="tracking-wider">DEMO DATA.</strong> This example was generated from fictional sources to show what a report
              looks like. None of the products, repositories or papers below are real.
            </p>
          </div>
        )}

        {/* Document header */}
        <header className="flex flex-col justify-between gap-6 border-b border-line pb-8 pt-8 sm:pt-12 lg:flex-row lg:items-end">
          <div className="flex max-w-3xl flex-col gap-2">
            <div className="flex flex-wrap items-center gap-2">
              {back && (
                <>
                  <Link to={back.to} className="no-print inline-flex items-center gap-1 text-label-md font-medium text-ink-muted hover:text-primary">
                    <ArrowLeft className="h-4 w-4" aria-hidden="true" /> {back.label}
                  </Link>
                  <span className="text-line" aria-hidden="true">/</span>
                </>
              )}
              <span className="meta">Research report · {categoryLabel(idea.category)}</span>
              <span className="text-line" aria-hidden="true">·</span>
              <span className="meta tabular-nums">{gen.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })}</span>
            </div>
            <h1 className="text-balance text-display-sm sm:text-headline-lg">{idea.title}</h1>
            <p className="text-pretty text-body-md text-ink-muted">{idea.description}</p>
            <p className="text-body-sm text-ink-muted">
              {report.sources.length} sources from {searchedProviders} of {lim.providers.length} search services ·{' '}
              {report.mode === 'live' ? 'written by a language model from retrieved evidence' : report.mode === 'demo' ? 'demo report' : 'evidence only: the AI writing step did not run (see the first line of the summary)'}
            </p>
          </div>
          {actions && <div className="no-print flex shrink-0 flex-wrap items-center gap-2 lg:max-w-md lg:justify-end">{actions}</div>}
        </header>

        {outdated && (
          <div role="alert" aria-label="Earlier method" className="panel-warning mt-6 flex flex-wrap items-center justify-between gap-3 rounded-lg p-4 text-body-sm">
            <p className="max-w-3xl text-pretty">
              <strong className="font-semibold">Earlier method.</strong> This report was made with an earlier, score-based method
              {report.methodology ? ` (${report.methodology})` : ''}. Its scores are kept below as a historical record only, not as a current
              assessment. Research it again for the current written analysis.
            </p>
            {onRerun && (
              <button type="button" className="btn-primary btn-sm no-print" onClick={onRerun}>
                <RotateCcw className="h-4 w-4" aria-hidden="true" /> Research again with the current method
              </button>
            )}
          </div>
        )}

        {hasBrief && (
          <div role="tablist" aria-label="Report view" className="no-print mt-6 inline-flex rounded-lg border border-line bg-surface-low p-1">
            {([['brief', 'Quick Brief'], ['deep', 'Deep Research']] as const).map(([v, label]) => (
              <button key={v} type="button" role="tab" aria-selected={view === v} onClick={() => setView(v)}
                className={`rounded-md px-4 py-1.5 text-label-md font-medium transition-colors ${view === v ? 'bg-surface text-primary shadow-sm' : 'text-ink-muted hover:text-ink'}`}>
                {label}
              </button>
            ))}
          </div>
        )}

        {view === 'brief' && report.brief ? (
          <div className="mt-8"><QuickBrief report={report} brief={report.brief} onDeep={() => setView('deep')} /></div>
        ) : (<>
        {/* Contents on small screens */}
        <details className="no-print group mt-6 rounded-lg border border-line bg-surface-low p-4 lg:hidden">
          <summary className="flex cursor-pointer list-none items-center justify-between text-sm font-semibold text-ink">
            Report contents <ChevronDown className="h-[18px] w-[18px] transition-transform group-open:rotate-180" aria-hidden="true" />
          </summary>
          <nav aria-label="Report sections" className="mt-3 grid grid-cols-1 gap-2 border-t border-line pt-3 sm:grid-cols-2">
            {SECTIONS.map(([id, label]) => (
              <a key={id} href={`#${id}`} className="text-body-sm text-ink-muted hover:text-primary">{tocLabel(id, label)}</a>
            ))}
          </nav>
        </details>

        <div className="mt-8 grid grid-cols-1 items-start gap-8 lg:grid-cols-12">
          {/* Contents */}
          <aside className="no-print sticky top-24 hidden lg:col-span-3 lg:block">
            <nav aria-label="Table of contents" className="flex max-h-[calc(100vh-8rem)] flex-col gap-0.5 overflow-auto border-l border-line pl-4">
              <span className="note mb-1 text-secondary">Contents</span>
              {SECTIONS.map(([id, label]) => (
                <a key={id} href={`#${id}`} aria-current={active === id ? 'location' : undefined}
                  className={`py-1 text-body-sm transition-colors duration-150 ${active === id ? 'text-primary underline underline-offset-4' : 'text-ink-muted hover:text-ink'}`}>
                  {tocLabel(id, label)}
                </a>
              ))}
            </nav>
          </aside>

          <div className="min-w-0 lg:col-span-9">
            <div className="panel mb-2 p-5">
              <p className="note mb-3 text-secondary">Reading this report</p>
              <LabelLegend single />
              <p className="mt-3 text-body-sm text-ink-muted">Hover or focus a source tag such as <span className="font-mono text-mono-md text-primary">[S1]</span> to see where a claim came from.</p>
            </div>

            <Section id="findings" n={1} title="Key findings">
              <div className="card border-l-4 border-l-primary px-6 py-3"><ClaimList claims={report.executive_summary} /></div>
              {finalOnly.length > 0 && (
                <Details summary="Final assessment: decision, open questions and assumptions">
                  <ClaimList claims={finalOnly} />
                </Details>
              )}
            </Section>

            <Section id="overview" n={2} title="Idea and problem overview">
                <Sub id="d-understanding" title="How we understood your idea" aside={<Pill tone="sand">{profile.generated_by === 'llm' ? 'Structured by language model' : 'Structured by keyword extraction'}</Pill>}>
              <dl className="grid gap-4 sm:grid-cols-2">
                {[
                  ['Core problem', profile.core_problem],
                  ['Proposed solution', profile.proposed_solution],
                  ['Target audience', profile.target_audience],
                  ['Main functionality', profile.main_functionality],
                ].map(([k, v]) => (
                  <div key={k} className="card p-4">
                    <dt className="eyebrow">{k}</dt>
                    <dd className="mt-1.5 leading-relaxed text-ink">{v}</dd>
                  </div>
                ))}
              </dl>
              <div className="mt-5 flex flex-wrap gap-2">
                <span className="mr-1 text-sm text-ink-muted">Key features:</span>
                {profile.key_features.map((f) => <Pill key={f} tone="oxblood">{f}</Pill>)}
              </div>
              <Details summary="Keywords and the searches we ran">
                <p className="mb-2"><span className="text-ink-muted">Keywords:</span> {profile.keywords.join(', ')}</p>
                {profile.alternative_terms.length > 0 && <p className="mb-2"><span className="text-ink-muted">Also known as:</span> {profile.alternative_terms.join(', ')}</p>}
                <div className="grid gap-3 sm:grid-cols-3">
                  {(['web', 'github', 'academic'] as const).map((k) => (
                    <div key={k}>
                      <p className="eyebrow mb-1">{k}</p>
                      <ul className="space-y-0.5 text-xs text-ink">
                        {profile.search_queries[k].map((q) => <li key={q}>“{q}”</li>)}
                      </ul>
                    </div>
                  ))}
                </div>
              </Details>
                </Sub>
                <Sub id="d-audience" title="Problem and target audience">
              <ClaimList claims={report.problem_audience} />
                </Sub>
            </Section>

            <Section id="landscape" n={3} title="Competitive landscape and existing solutions">
              <div className="space-y-4">
                <Sub id="d-competitors" title="Existing products">
              {report.competitors.length ? (
                <div className="grid gap-4 sm:grid-cols-2">
                  {report.competitors.map((c) => (
                    <div key={c.url} className="card flex flex-col p-5">
                      <div className="flex items-start justify-between gap-3">
                        <h4 className="text-headline-sm">{c.name}</h4>
                        <Pill tone={c.kind === 'direct' ? 'clay' : c.kind === 'indirect' ? 'sage' : 'sand'}>{c.kind}</Pill>
                      </div>
                      <ExtLink href={c.url} className="mt-1 truncate text-xs">{c.url.replace(/^https?:\/\/(www\.)?/, '').replace(/\/$/, '')}</ExtLink>
                      <p className="mt-3 flex-1 text-sm leading-relaxed text-ink">
                        {c.description.text} <Cites ids={c.source_ids} />
                      </p>
                      <div className="mt-3 flex items-center justify-between gap-2">
                        <LabelBadge label={c.description.label} />
                        <span className="text-xs text-ink-muted">relevance {Math.round(c.relevance * 100)}%</span>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <Empty>
                  {lim.providers.find((p) => p.provider === 'tavily')?.available
                    ? 'No competitors were identified among the web sources searched. That is not proof that none exist.'
                    : 'Web search was not available for this report, so existing products were not searched. Add a Tavily key to enable it.'}
                </Empty>
              )}
                </Sub>
                <Sub id="d-comparison" title="Feature comparison">
              {report.comparison.rows.length ? (
                <>
                  <div className="overflow-x-auto rounded-xl border border-line/70 bg-surface">
                    <table className="w-full min-w-[36rem] border-collapse text-sm">
                      <caption className="sr-only">Which key features each competitor's retrieved text mentions</caption>
                      <thead>
                        <tr className="bg-surface-mid/40 text-left">
                          <th scope="col" className="px-4 py-3 font-medium text-ink-muted">Product</th>
                          {report.comparison.features.map((f) => (
                            <th key={f} scope="col" className="px-3 py-3 text-xs font-medium text-ink-muted">{f}</th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {report.comparison.rows.map((r) => (
                          <tr key={r.competitor} className="border-t border-line/50">
                            <th scope="row" className="px-4 py-3 text-left font-medium text-primary">
                              {r.competitor} <Cites ids={[r.source_id]} />
                            </th>
                            {report.comparison.features.map((f) => (
                              <td key={f} className="px-3 py-3">
                                {r.cells[f] === 'mentioned' ? (
                                  <span className="inline-flex items-center gap-1 text-ink-muted"><Check className="h-4 w-4" aria-hidden="true" /> mentioned</span>
                                ) : (
                                  <span className="inline-flex items-center gap-1 text-muted"><Minus className="h-4 w-4" aria-hidden="true" /> not found</span>
                                )}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <p className="mt-3 text-xs text-ink-muted">{report.comparison.method}</p>
                </>
              ) : (
                <Empty>No comparison is possible without retrieved competitors.</Empty>
              )}
                </Sub>
                <Sub id="d-open-source" title="Open-source alternatives">
              {report.open_source.length ? (
                <ul className="divide-y divide-line/50 rounded-xl border border-line/70 bg-surface">
                  {report.open_source.map((r) => (
                    <li key={r.url} className="flex flex-col gap-2 p-4 sm:flex-row sm:items-start sm:justify-between">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <FolderGit2 className="h-4 w-4 text-ink-muted" aria-hidden="true" />
                          <ExtLink href={r.url} className="font-medium">{r.full_name}</ExtLink>
                          <Cites ids={[r.source_id]} />
                        </div>
                        {r.description && <p className="mt-1 text-sm text-ink">{r.description}</p>}
                        {r.relevance_note && <p className="mt-1 text-sm text-ink">{r.relevance_note}</p>}
                      </div>
                      <div className="flex shrink-0 flex-wrap items-center gap-3 text-xs text-ink-muted">
                        {r.stars != null && <span className="inline-flex items-center gap-1"><Star className="h-3.5 w-3.5" aria-hidden="true" />{r.stars.toLocaleString()}</span>}
                        {r.language && <span className="inline-flex items-center gap-1"><Code2 className="h-3.5 w-3.5" aria-hidden="true" />{r.language}</span>}
                        {r.updated_at && <span>updated {r.updated_at.slice(0, 10)}</span>}
                        <LabelBadge label={r.label} />
                      </div>
                    </li>
                  ))}
                </ul>
              ) : (
                <Empty>No relevant repositories were found in the GitHub searches run.</Empty>
              )}
                </Sub>
                <Sub id="d-research" title="Relevant academic research">
              {report.research.length ? (
                <ul className="space-y-4">
                  {report.research.map((p) => (
                    <li key={p.source_id} className="card p-5">
                      <div className="flex flex-wrap items-center gap-2">
                        <Pill tone={p.relationship === 'direct' ? 'clay' : 'sand'}>{p.relationship === 'direct' ? 'Directly related' : 'Background'}</Pill>
                        {p.cross_verified && <Pill tone="sage">Found in two indexes</Pill>}
                        <Cites ids={[p.source_id]} />
                      </div>
                      <h4 className="mt-2 text-title-lg">
                        <ExtLink href={p.url} className="font-display text-primary no-underline hover:underline">{p.title}</ExtLink>
                      </h4>
                      <p className="mt-1 text-xs text-ink-muted">
                        {p.authors.slice(0, 4).join(', ')}{p.authors.length > 4 ? ' et al.' : ''} · {p.year ?? 'n.d.'}
                        {p.venue ? ` · ${p.venue}` : ''}{p.citation_count != null ? ` · cited ${p.citation_count}×` : ''}
                        {p.doi ? ` · DOI ${p.doi}` : ''}
                      </p>
                      <p className="mt-3 flex items-start gap-2 text-sm text-ink">
                        <BookOpen className="mt-0.5 h-4 w-4 shrink-0 text-tertiary" aria-hidden="true" />
                        <span>{p.explanation.text} <span className="ml-1"><LabelBadge label={p.explanation.label} /></span></span>
                      </p>
                      {p.abstract && <Details summary="Abstract"><p className="leading-relaxed text-ink">{p.abstract}</p></Details>}
                    </li>
                  ))}
                </ul>
              ) : (
                <Empty>No relevant papers were found in the academic sources searched.</Empty>
              )}
                </Sub>
                {/* What exists comes first; how the idea compares with it follows. */}
                {q.existing_work && <SectionCard s={q.existing_work} />}
              </div>
            </Section>

            <Section id="originality" n={4} title="Originality, differentiation and opportunities">
              <div className="space-y-4">
                {q.originality && <SectionCard s={q.originality} />}
                {q.differentiation && <SectionCard s={q.differentiation} />}
                {q.potential && <SectionCard s={q.potential} />}
                {!hasSections && (
                <Sub id="d-novelty" title="Novelty and similarity">
              <div className="panel p-5">
                <ClaimList claims={[report.novelty.statement]} />
              </div>
              <p className="mt-3 text-xs text-ink-muted">We never call an idea original. We can only report what the sources searched did and did not show.</p>
                </Sub>
                )}
                <Sub id="d-gaps" title="Market gaps and opportunities">
              <ClaimList claims={report.gaps} />
                </Sub>
                <Sub id="d-differentiation" title="Differentiation strategies">
              <ol className="grid gap-4 sm:grid-cols-2">
                {report.differentiation.map((d, i) => (
                  <li key={d.title} className="card relative p-5 pl-12">
                    <span className="note-lg absolute left-4 top-3 text-secondary">{i + 1}</span>
                    <h4 className="text-title-lg">{d.title}</h4>
                    <p className="mt-2 text-sm text-ink">{d.rationale.text} <Cites ids={d.rationale.source_ids} /></p>
                    <div className="mt-2"><LabelBadge label={d.rationale.label} /></div>
                  </li>
                ))}
              </ol>
                </Sub>
              </div>
            </Section>

            <Section id="feasibility" n={5} title="Technical and practical feasibility">
              <div className="space-y-4">
                {q.feasibility && <SectionCard s={q.feasibility} />}
                <Sub id="d-feasibility" title="Feasibility factors" aside={report.feasibility.complexity && <Pill tone={levelTone(report.feasibility.complexity)}>{report.feasibility.complexity} complexity</Pill>}>
              <ul className="grid gap-3 sm:grid-cols-2">
                {report.feasibility.factors.map((f) => (
                  <li key={f.name} className="card p-4">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-primary">{f.name}</span>
                      <Pill tone={levelTone(f.level)}>{f.level}</Pill>
                    </div>
                    <p className="mt-1.5 text-sm text-ink">{f.note}</p>
                  </li>
                ))}
              </ul>
              <div className="mt-5 grid gap-4 sm:grid-cols-2">
                {([
                  ['External APIs', report.feasibility.external_apis],
                  ['Data dependencies', report.feasibility.data_dependencies],
                  ['Likely bottlenecks', report.feasibility.bottlenecks],
                  ['Security considerations', report.feasibility.security],
                ] as const).filter(([, v]) => v.length).map(([k, v]) => (
                  <div key={k}>
                    <p className="eyebrow mb-1.5">{k}</p>
                    <ul className="list-disc space-y-1 pl-5 text-sm text-ink">{v.map((x) => <li key={x}>{x}</li>)}</ul>
                  </div>
                ))}
              </div>
              <div className="mt-5">
                <p className="eyebrow mb-1">Estimated effort</p>
                <ClaimList claims={[report.feasibility.effort_estimate]} compact />
              </div>
              {report.feasibility.building_blocks.length > 0 && (
                <p className="mt-2 text-sm text-ink-muted">Possible building blocks: <Cites ids={report.feasibility.building_blocks} /></p>
              )}
                </Sub>
                <Sub id="d-stack" title="Recommended technology stack" aside={<LabelBadge label="INFERRED" />}>
              <div className="overflow-x-auto rounded-xl border border-line/70 bg-surface">
                <table className="w-full text-sm">
                  <caption className="sr-only">Suggested technology choices</caption>
                  <thead>
                    <tr className="bg-surface-mid/40 text-left text-ink-muted">
                      <th scope="col" className="px-4 py-2.5 font-medium">Layer</th>
                      <th scope="col" className="px-4 py-2.5 font-medium">Choice</th>
                      <th scope="col" className="px-4 py-2.5 font-medium">Why</th>
                    </tr>
                  </thead>
                  <tbody>
                    {report.stack.map((s) => (
                      <tr key={s.layer + s.choice} className="border-t border-line/50 align-top">
                        <th scope="row" className="px-4 py-3 text-left font-medium text-ink-muted">{s.layer}</th>
                        <td className="px-4 py-3 text-primary">{s.choice}</td>
                        <td className="px-4 py-3 text-ink">{s.reason}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
                </Sub>
                <Sub id="d-risks" title="Potential risks">
              <ul className="space-y-3">
                {report.risks.map((r) => (
                  <li key={r.risk} className="card grid gap-2 p-4 sm:grid-cols-[1fr_auto]">
                    <div>
                      <p className="font-medium text-primary">{r.risk}</p>
                      <p className="mt-1 text-sm text-ink"><span className="text-ink-muted">Mitigation:</span> {r.mitigation}</p>
                    </div>
                    <div className="flex items-start gap-2 sm:flex-col sm:items-end">
                      <Pill tone={levelTone(r.severity)}>{r.severity}</Pill>
                      <LabelBadge label={r.label} />
                    </div>
                  </li>
                ))}
              </ul>
                </Sub>
              </div>
            </Section>

            <Section id="plan" n={6} title="Recommended action plan">
                <Sub id="d-mvp" title="Recommended MVP" aside={<LabelBadge label="INFERRED" />}>
              <p className="max-w-3xl text-body-lg text-ink">{report.mvp.summary}</p>
              <div className="mt-5 grid gap-5 md:grid-cols-3">
                <ListCard title="In the first version" items={report.mvp.features} tone="oxblood" />
                <ListCard title="Not yet" items={report.mvp.out_of_scope} tone="taupe" />
                <ListCard title="Architecture" items={report.mvp.architecture} tone="olive" />
              </div>
                </Sub>
                <Sub id="d-roadmap" title="Development roadmap" aside={<LabelBadge label="INFERRED" />}>
              <ol className="relative space-y-6 border-l border-dashed border-muted pl-6">
                {report.roadmap.map((p) => (
                  <li key={p.phase} className="relative">
                    <span className="absolute -left-[1.85rem] top-1.5 h-3 w-3 rounded-full border-2 border-surface bg-primary" aria-hidden="true" />
                    <div className="flex flex-wrap items-baseline gap-3">
                      <h4 className="text-title-lg">{p.phase}</h4>
                      <span className="note text-tertiary">{p.duration}</span>
                    </div>
                    <ul className="mt-1 list-disc space-y-0.5 pl-5 text-sm text-ink">{p.items.map((x) => <li key={x}>{x}</li>)}</ul>
                  </li>
                ))}
              </ol>
                </Sub>
            </Section>

            <Section id="library" n={7} title="Research library and sources">
                <Sub id="d-limitations" title="Search coverage and limitations">
              <div className="overflow-x-auto rounded-xl border border-line/70 bg-surface">
                <table className="w-full min-w-[32rem] text-sm">
                  <caption className="sr-only">Which research sources were searched</caption>
                  <thead>
                    <tr className="bg-surface-mid/40 text-left text-ink-muted">
                      <th scope="col" className="px-4 py-2.5 font-medium">Source</th>
                      <th scope="col" className="px-4 py-2.5 font-medium">Status</th>
                      <th scope="col" className="px-4 py-2.5 font-medium">Queries ok / failed</th>
                      <th scope="col" className="px-4 py-2.5 font-medium">Results kept</th>
                    </tr>
                  </thead>
                  <tbody>
                    {lim.providers.map((p) => (
                      <tr key={p.provider} className="border-t border-line/50">
                        <th scope="row" className="px-4 py-2.5 text-left font-medium text-primary">{p.label}</th>
                        <td className="px-4 py-2.5">
                          {!p.available ? <Pill tone="plum">not searched</Pill> : p.queries_ok === 0 ? <Pill tone="clay">failed</Pill> : <Pill tone="sage">searched</Pill>}
                        </td>
                        <td className="px-4 py-2.5 tabular-nums">{p.queries_ok} / {p.queries_failed}</td>
                        <td className="px-4 py-2.5 tabular-nums">{p.results}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <ul className="mt-4 space-y-1.5 text-sm text-ink">
                {lim.notes.map((n) => (
                  <li key={n} className="flex gap-2"><FlaskConical className="mt-0.5 h-4 w-4 shrink-0 text-muted" aria-hidden="true" />{n}</li>
                ))}
              </ul>
              <p className="mt-3 text-xs text-ink-muted">Retrieved {new Date(lim.retrieved_at).toLocaleString()}.</p>
              <Details summary={`Every search we ran (${lim.searches.length})`}>
                <ul className="space-y-1 text-xs">
                  {lim.searches.map((s, i) => (
                    <li key={i} className="flex flex-wrap gap-x-3">
                      <span className="w-28 text-ink-muted">{s.provider.replace('_', ' ')}</span>
                      <span className="text-ink">“{s.query}”</span>
                      <span className={s.status === 'ok' ? 'text-ink-muted' : 'text-secondary'}>
                        {s.status === 'ok' ? `${s.result_count} results` : s.status}{s.error ? `: ${s.error}` : ''}
                      </span>
                    </li>
                  ))}
                </ul>
              </Details>
              {report.validation.length > 0 && (
                <Details summary={`Evidence checks that changed this report (${report.validation.length})`}>
                  <ul className="space-y-1.5 text-xs text-ink">
                    {report.validation.map((v, i) => (
                      <li key={i}><Pill tone={v.severity === 'error' ? 'clay' : 'sand'}>{v.severity}</Pill> {v.message}</li>
                    ))}
                  </ul>
                </Details>
              )}
                </Sub>
                <Sub id="d-sources" title="Sources">
              {report.sources.length ? (
                <ol className="space-y-2.5 text-sm">
                  {report.sources.map((s) => (
                    <li key={s.id} id={`src-${s.id}`} className="cite-flash grid scroll-mt-24 grid-cols-[3rem_1fr] gap-2 rounded-sm px-1">
                      <span className="font-mono text-mono-md text-primary">[{s.id}]</span>
                      <div className="min-w-0">
                        <ExtLink href={s.url} className="break-words">{s.title}</ExtLink>
                        <p className="text-xs text-ink-muted">
                          {s.type} · {String((s.metadata.providers as string[] | undefined)?.join(' + ') ?? s.provider).replace(/_/g, ' ')} · {s.verification}
                          {s.verification_note ? ` · ${s.verification_note}` : ''}
                        </p>
                      </div>
                    </li>
                  ))}
                </ol>
              ) : (
                <Empty>No sources were retrieved for this report.</Empty>
              )}
                </Sub>
                {report.scores.length > 0 && (
                <Sub id="d-scores" title="Earlier scores (historical)">
                <p className="max-w-3xl text-body-sm text-ink-muted">
                  Made with an earlier, score-based method that Concept Desk no longer uses. Kept for reference only; they are not a current
                  assessment and can't be compared with new reports.
                </p>
                <Details summary="Show the earlier scores">
                  <ScoreBars scores={report.scores} />
                  <div className="mt-4 grid gap-4 md:grid-cols-2">
                    {report.scores.map((s) => <ScoreMethod key={s.key} s={s} />)}
                  </div>
                </Details>
                </Sub>
                )}
            </Section>
          </div>
        </div>
        </>)}
      </article>
    </SourcesContext.Provider>
  )
}

function ListCard({ title, items, tone }: { title: string; items: string[]; tone: 'oxblood' | 'taupe' | 'olive' }) {
  const bar = { oxblood: 'border-t-primary', taupe: 'border-t-muted', olive: 'border-t-ink-muted' }[tone]
  return (
    <div className={`card border-t-2 p-5 ${bar}`}>
      <p className="eyebrow mb-2">{title}</p>
      <ul className="space-y-1.5 text-sm text-ink">
        {items.map((x) => <li key={x} className="flex gap-2"><span className="text-secondary" aria-hidden="true">•</span>{x}</li>)}
      </ul>
    </div>
  )
}

function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="panel flex items-start gap-3 p-5 text-sm text-ink">
      <LabelBadge label="NOT_FOUND" className="mt-0.5" />
      <p>{children}</p>
    </div>
  )
}
