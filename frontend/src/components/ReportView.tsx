import {
  BookOpen,
  Check,
  ChevronDown,
  CircleAlert,
  Code2,
  FlaskConical,
  FolderGit2,
  Minus,
  Star,
} from 'lucide-react'
import { useMemo, useState, type ReactNode } from 'react'
import type { Report, Score, Source } from '../lib/types'
import { categoryLabel } from '../lib/types'
import { Sparkle, VineDivider } from './Botanicals'
import { Cites, ClaimList, ConfidenceDots, ExtLink, LabelBadge, LabelLegend, SourcesContext } from './Evidence'

export const SECTIONS = [
  ['summary', 'Executive summary'],
  ['understanding', 'Understanding your idea'],
  ['audience', 'Problem and audience'],
  ['competitors', 'Existing products'],
  ['comparison', 'Feature comparison'],
  ['open-source', 'Open-source alternatives'],
  ['research', 'Academic research'],
  ['novelty', 'Novelty and similarity'],
  ['feasibility', 'Technical feasibility'],
  ['stack', 'Technology stack'],
  ['gaps', 'Gaps and opportunities'],
  ['differentiation', 'Differentiation'],
  ['mvp', 'Recommended MVP'],
  ['roadmap', 'Roadmap'],
  ['risks', 'Risks'],
  ['assessment', 'Final assessment'],
  ['scores', 'Scores and method'],
  ['limitations', 'Search coverage'],
  ['sources', 'Sources'],
] as const

function Section({ id, n, title, children, aside }: { id: string; n?: number; title: string; children: ReactNode; aside?: ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-h`} className="scroll-mt-24 animate-[fade-up_.5s_ease-out_both] py-10">
      <div className="mb-5 flex flex-wrap items-baseline justify-between gap-3">
        <h2 id={`${id}-h`} className="flex items-baseline gap-3 text-[1.9rem] leading-tight sm:text-[2.2rem]">
          {n !== undefined && <span className="font-display text-xl italic text-powder">{String(n).padStart(2, '0')}</span>}
          {title}
        </h2>
        {aside}
      </div>
      {children}
    </section>
  )
}

function Details({ summary, children }: { summary: string; children: ReactNode }) {
  return (
    <details className="group mt-3 rounded-[3px] border border-sand/60 bg-paper/50">
      <summary className="flex cursor-pointer list-none items-center gap-2 px-3.5 py-2.5 text-sm text-olive hover:text-oxblood">
        <ChevronDown className="h-4 w-4 transition-transform group-open:rotate-180" aria-hidden="true" />
        {summary}
      </summary>
      <div className="border-t border-sand/50 px-3.5 py-3 text-sm">{children}</div>
    </details>
  )
}

function Pill({ children, tone = 'sand' }: { children: ReactNode; tone?: 'sand' | 'clay' | 'sage' | 'plum' | 'oxblood' }) {
  const t = {
    sand: 'bg-sand/40 text-moss',
    clay: 'bg-clay/15 text-clay',
    sage: 'bg-sage/15 text-[#6b5f22]',
    plum: 'bg-plum/10 text-plum',
    oxblood: 'bg-oxblood/10 text-oxblood',
  }[tone]
  return <span className={`inline-flex items-center rounded-[2px] px-2 py-0.5 text-xs font-medium ${t}`}>{children}</span>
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
              <span className="text-moss">{s.name}</span>
              {s.value === null ? (
                <span className="text-xs italic text-plum">not scored: too little evidence</span>
              ) : (
                <span className="tabular-nums text-bark">
                  <span className="font-display text-xl font-semibold text-oxblood">{s.value}</span>
                  <span className="text-olive">/100 · {s.band}</span>
                </span>
              )}
            </div>
            <div className="h-2.5 w-full overflow-hidden rounded-full bg-chalk/60" role="img"
              aria-label={s.value === null ? `${s.name}: not scored, insufficient evidence` : `${s.name}: ${s.value} out of 100, ${s.band}`}
              style={s.value === null ? { backgroundImage: 'repeating-linear-gradient(135deg, rgb(182 154 129 / .35) 0 4px, transparent 4px 8px)' } : undefined}>
              {s.value !== null && (
                <div
                  className="h-full rounded-full bg-oxblood transition-[width] duration-700"
                  style={{ width: `${Math.max(2, s.value)}%`, opacity: hover && hover !== s.key ? 0.45 : 1 }}
                />
              )}
            </div>
            {hover === s.key && (
              <div role="tooltip" className="absolute right-0 top-full z-20 mt-1 w-64 rounded-[3px] border border-sand bg-cream p-2.5 text-xs text-moss shadow-[var(--shadow-lift)]">
                {s.explanation}
                <div className="mt-1.5"><ConfidenceDots level={s.confidence} /></div>
              </div>
            )}
          </li>
        ))}
      </ul>
      <figcaption className="mt-4 text-xs text-olive">
        Transparent heuristics over the sources retrieved. Not probabilities, and not a prediction of success.
      </figcaption>
    </figure>
  )
}

function ScoreMethod({ s }: { s: Score }) {
  return (
    <div className="card p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-xl">{s.name}</h3>
        {s.value === null ? (
          <span className="text-sm italic text-plum">not scored</span>
        ) : (
          <span className="font-display text-2xl font-semibold text-oxblood">
            {s.value}
            <span className="font-sans text-sm font-normal text-olive">/100</span>
          </span>
        )}
      </div>
      <div className="mt-1 flex flex-wrap items-center gap-3">
        <Pill tone={s.value === null ? 'plum' : 'sand'}>{s.value === null ? 'insufficient evidence' : s.band}</Pill>
        <ConfidenceDots level={s.confidence} />
      </div>
      <p className="mt-3 text-sm text-bark">{s.explanation}</p>
      <Details summary="How this was calculated">
        <p className="eyebrow mb-1">Criteria</p>
        <ul className="mb-3 list-disc pl-5 text-moss">
          {s.criteria.map((c) => <li key={c}>{c}</li>)}
        </ul>
        <p className="eyebrow mb-1">Formula</p>
        <p className="mb-3 font-mono text-xs text-bark">{s.method}</p>
        <p className="eyebrow mb-1">Inputs</p>
        <dl className="mb-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-xs">
          {Object.entries(s.inputs).map(([k, v]) => (
            <div key={k} className="contents">
              <dt className="text-olive">{k.replace(/_/g, ' ')}</dt>
              <dd className="font-mono text-bark">{Array.isArray(v) ? v.join(', ') || 'none' : String(v)}</dd>
            </div>
          ))}
        </dl>
        {s.source_ids.length > 0 && (
          <p className="text-xs text-olive">Evidence read: <Cites ids={s.source_ids} /></p>
        )}
        <p className="mt-2 text-xs italic text-olive">{s.disclaimer}</p>
      </Details>
    </div>
  )
}

/* ───────────────────────── main report ───────────────────────── */

export function ReportView({ report, actions }: { report: Report; actions?: ReactNode }) {
  const sources = useMemo(() => new Map<string, Source>(report.sources.map((s) => [s.id, s])), [report.sources])
  const { idea, profile } = report
  const gen = new Date(report.generated_at)
  const lim = report.limitations
  const searchedProviders = lim.providers.filter((p) => p.available && p.queries_ok > 0).length

  return (
    <SourcesContext.Provider value={sources}>
      <article className="mx-auto max-w-6xl px-5 sm:px-8">
        {report.is_demo && (
          <div role="note" className="mt-6 flex items-start gap-3 rounded-[3px] border border-plum/40 bg-plum px-4 py-3 text-sm text-cream">
            <CircleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <p>
              <strong className="tracking-wider">DEMO DATA.</strong> This example was generated from fictional sources to show what a report
              looks like. None of the products, repositories or papers below are real.
            </p>
          </div>
        )}

        {/* Header */}
        <header className="border-b border-sand/70 pb-10 pt-10 sm:pt-14">
          <p className="eyebrow flex items-center gap-2">
            <Sparkle className="h-2.5 w-2.5 text-powder" /> Research report · {categoryLabel(idea.category)}
          </p>
          <h1 className="mt-3 max-w-4xl text-5xl leading-[1.02] sm:text-6xl">{idea.title}</h1>
          <p className="mt-4 max-w-3xl text-lg leading-relaxed text-bark">{idea.description}</p>
          <div className="mt-6 flex flex-wrap items-center gap-x-5 gap-y-2 text-sm text-olive">
            <span>Researched {gen.toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' })}</span>
            <span aria-hidden="true">·</span>
            <span>{report.sources.length} sources from {searchedProviders} of {lim.providers.length} search services</span>
            <span aria-hidden="true">·</span>
            <span>
              {report.mode === 'live' ? 'Written by a language model from retrieved evidence' : report.mode === 'demo' ? 'Demo report' : 'Evidence only: the AI writing step did not run (see the first line of the summary)'}
            </span>
          </div>
          {actions && <div className="no-print mt-7 flex flex-wrap gap-3">{actions}</div>}
        </header>

        <div className="grid gap-10 lg:grid-cols-[13rem_1fr]">
          {/* Contents */}
          <nav aria-label="Report sections" className="no-print hidden lg:block">
            <ol className="sticky top-24 max-h-[calc(100vh-8rem)] space-y-0.5 overflow-auto py-10 text-sm">
              {SECTIONS.map(([id, label], i) => (
                <li key={id}>
                  <a href={`#${id}`} className="flex gap-2 rounded-[2px] px-2 py-1 text-olive hover:bg-chalk/40 hover:text-oxblood">
                    <span className="w-5 text-right font-display italic text-taupe">{i < 16 ? i + 1 : '·'}</span>
                    {label}
                  </a>
                </li>
              ))}
            </ol>
          </nav>

          <div className="min-w-0">
            {/* At a glance */}
            <div className="mt-10 grid gap-6 md:grid-cols-[1.25fr_1fr]">
              <div className="card p-6">
                <p className="eyebrow mb-4">At a glance</p>
                <ScoreBars scores={report.scores} />
              </div>
              <div className="card-sand p-6">
                <p className="eyebrow mb-3">Reading this report</p>
                <LabelLegend single />
                <p className="hand mt-4 text-lg leading-tight">hover a source tag like <span className="font-mono text-sm text-oxblood">S1</span> to see where a claim came from</p>
              </div>
            </div>

            <Section id="summary" n={1} title="Executive summary">
              <ClaimList claims={report.executive_summary} />
            </Section>
            <VineDivider />

            <Section id="understanding" n={2} title="Understanding your idea"
              aside={<Pill tone="sand">{profile.generated_by === 'llm' ? 'Structured by language model' : 'Structured by keyword extraction'}</Pill>}>
              <dl className="grid gap-4 sm:grid-cols-2">
                {[
                  ['Core problem', profile.core_problem],
                  ['Proposed solution', profile.proposed_solution],
                  ['Target audience', profile.target_audience],
                  ['Main functionality', profile.main_functionality],
                ].map(([k, v]) => (
                  <div key={k} className="card p-4">
                    <dt className="eyebrow">{k}</dt>
                    <dd className="mt-1.5 leading-relaxed text-bark">{v}</dd>
                  </div>
                ))}
              </dl>
              <div className="mt-5 flex flex-wrap gap-2">
                <span className="mr-1 text-sm text-olive">Key features:</span>
                {profile.key_features.map((f) => <Pill key={f} tone="oxblood">{f}</Pill>)}
              </div>
              <Details summary="Keywords and the searches we ran">
                <p className="mb-2"><span className="text-olive">Keywords:</span> {profile.keywords.join(', ')}</p>
                {profile.alternative_terms.length > 0 && <p className="mb-2"><span className="text-olive">Also known as:</span> {profile.alternative_terms.join(', ')}</p>}
                <div className="grid gap-3 sm:grid-cols-3">
                  {(['web', 'github', 'academic'] as const).map((k) => (
                    <div key={k}>
                      <p className="eyebrow mb-1">{k}</p>
                      <ul className="space-y-0.5 text-xs text-bark">
                        {profile.search_queries[k].map((q) => <li key={q}>“{q}”</li>)}
                      </ul>
                    </div>
                  ))}
                </div>
              </Details>
            </Section>

            <Section id="audience" n={3} title="Problem and target audience">
              <ClaimList claims={report.problem_audience} />
            </Section>
            <VineDivider />

            <Section id="competitors" n={4} title="Existing products and competitors">
              {report.competitors.length ? (
                <div className="grid gap-4 sm:grid-cols-2">
                  {report.competitors.map((c) => (
                    <div key={c.url} className="card flex flex-col p-5">
                      <div className="flex items-start justify-between gap-3">
                        <h3 className="text-2xl leading-tight">{c.name}</h3>
                        <Pill tone={c.kind === 'direct' ? 'clay' : c.kind === 'indirect' ? 'sage' : 'sand'}>{c.kind}</Pill>
                      </div>
                      <ExtLink href={c.url} className="mt-1 truncate text-xs">{c.url.replace(/^https?:\/\/(www\.)?/, '').replace(/\/$/, '')}</ExtLink>
                      <p className="mt-3 flex-1 text-sm leading-relaxed text-bark">
                        {c.description.text} <Cites ids={c.source_ids} />
                      </p>
                      <div className="mt-3 flex items-center justify-between gap-2">
                        <LabelBadge label={c.description.label} />
                        <span className="text-xs text-olive">relevance {Math.round(c.relevance * 100)}%</span>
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
            </Section>

            <Section id="comparison" n={5} title="Competitor feature comparison">
              {report.comparison.rows.length ? (
                <>
                  <div className="overflow-x-auto rounded-[3px] border border-sand/70 bg-cream">
                    <table className="w-full min-w-[36rem] border-collapse text-sm">
                      <caption className="sr-only">Which key features each competitor's retrieved text mentions</caption>
                      <thead>
                        <tr className="bg-chalk/40 text-left">
                          <th scope="col" className="px-4 py-3 font-medium text-moss">Product</th>
                          {report.comparison.features.map((f) => (
                            <th key={f} scope="col" className="px-3 py-3 text-xs font-medium text-moss">{f}</th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {report.comparison.rows.map((r) => (
                          <tr key={r.competitor} className="border-t border-sand/50">
                            <th scope="row" className="px-4 py-3 text-left font-medium text-oxblood">
                              {r.competitor} <Cites ids={[r.source_id]} />
                            </th>
                            {report.comparison.features.map((f) => (
                              <td key={f} className="px-3 py-3">
                                {r.cells[f] === 'mentioned' ? (
                                  <span className="inline-flex items-center gap-1 text-olive"><Check className="h-4 w-4" aria-hidden="true" /> mentioned</span>
                                ) : (
                                  <span className="inline-flex items-center gap-1 text-taupe"><Minus className="h-4 w-4" aria-hidden="true" /> not found</span>
                                )}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <p className="mt-3 text-xs text-olive">{report.comparison.method}</p>
                </>
              ) : (
                <Empty>No comparison is possible without retrieved competitors.</Empty>
              )}
            </Section>
            <VineDivider />

            <Section id="open-source" n={6} title="Open-source alternatives">
              {report.open_source.length ? (
                <ul className="divide-y divide-sand/50 rounded-[3px] border border-sand/70 bg-cream">
                  {report.open_source.map((r) => (
                    <li key={r.url} className="flex flex-col gap-2 p-4 sm:flex-row sm:items-start sm:justify-between">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <FolderGit2 className="h-4 w-4 text-olive" aria-hidden="true" />
                          <ExtLink href={r.url} className="font-medium">{r.full_name}</ExtLink>
                          <Cites ids={[r.source_id]} />
                        </div>
                        {r.description && <p className="mt-1 text-sm text-bark">{r.description}</p>}
                      </div>
                      <div className="flex shrink-0 flex-wrap items-center gap-3 text-xs text-olive">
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
            </Section>

            <Section id="research" n={7} title="Relevant academic research">
              {report.research.length ? (
                <ul className="space-y-4">
                  {report.research.map((p) => (
                    <li key={p.source_id} className="card p-5">
                      <div className="flex flex-wrap items-center gap-2">
                        <Pill tone={p.relationship === 'direct' ? 'clay' : 'sand'}>{p.relationship === 'direct' ? 'Directly related' : 'Background'}</Pill>
                        {p.cross_verified && <Pill tone="sage">Found in two indexes</Pill>}
                        <Cites ids={[p.source_id]} />
                      </div>
                      <h3 className="mt-2 text-xl leading-snug">
                        <ExtLink href={p.url} className="font-display text-oxblood no-underline hover:underline">{p.title}</ExtLink>
                      </h3>
                      <p className="mt-1 text-xs text-olive">
                        {p.authors.slice(0, 4).join(', ')}{p.authors.length > 4 ? ' et al.' : ''} · {p.year ?? 'n.d.'}
                        {p.venue ? ` · ${p.venue}` : ''}{p.citation_count != null ? ` · cited ${p.citation_count}×` : ''}
                        {p.doi ? ` · DOI ${p.doi}` : ''}
                      </p>
                      <p className="mt-3 flex items-start gap-2 text-sm text-bark">
                        <BookOpen className="mt-0.5 h-4 w-4 shrink-0 text-sage" aria-hidden="true" />
                        <span>{p.explanation.text} <span className="ml-1"><LabelBadge label={p.explanation.label} /></span></span>
                      </p>
                      {p.abstract && <Details summary="Abstract"><p className="leading-relaxed text-bark">{p.abstract}</p></Details>}
                    </li>
                  ))}
                </ul>
              ) : (
                <Empty>No relevant papers were found in the academic sources searched.</Empty>
              )}
            </Section>
            <VineDivider />

            <Section id="novelty" n={8} title="Novelty and similarity">
              <div className="card-chalk p-5">
                <ClaimList claims={[report.novelty.statement]} />
              </div>
              <p className="mt-3 text-xs text-olive">We never call an idea original. We can only report what the sources searched did and did not show.</p>
            </Section>

            <Section id="feasibility" n={9} title="Technical feasibility" aside={<Pill tone={levelTone(report.feasibility.complexity)}>{report.feasibility.complexity} complexity</Pill>}>
              <ul className="grid gap-3 sm:grid-cols-2">
                {report.feasibility.factors.map((f) => (
                  <li key={f.name} className="card p-4">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-oxblood">{f.name}</span>
                      <Pill tone={levelTone(f.level)}>{f.level}</Pill>
                    </div>
                    <p className="mt-1.5 text-sm text-bark">{f.note}</p>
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
                    <ul className="list-disc space-y-1 pl-5 text-sm text-bark">{v.map((x) => <li key={x}>{x}</li>)}</ul>
                  </div>
                ))}
              </div>
              <div className="mt-5">
                <p className="eyebrow mb-1">Estimated effort</p>
                <ClaimList claims={[report.feasibility.effort_estimate]} compact />
              </div>
              {report.feasibility.building_blocks.length > 0 && (
                <p className="mt-2 text-sm text-olive">Possible building blocks: <Cites ids={report.feasibility.building_blocks} /></p>
              )}
            </Section>

            <Section id="stack" n={10} title="Recommended technology stack" aside={<LabelBadge label="INFERRED" />}>
              <div className="overflow-x-auto rounded-[3px] border border-sand/70 bg-cream">
                <table className="w-full text-sm">
                  <caption className="sr-only">Suggested technology choices</caption>
                  <thead>
                    <tr className="bg-chalk/40 text-left text-moss">
                      <th scope="col" className="px-4 py-2.5 font-medium">Layer</th>
                      <th scope="col" className="px-4 py-2.5 font-medium">Choice</th>
                      <th scope="col" className="px-4 py-2.5 font-medium">Why</th>
                    </tr>
                  </thead>
                  <tbody>
                    {report.stack.map((s) => (
                      <tr key={s.layer + s.choice} className="border-t border-sand/50 align-top">
                        <th scope="row" className="px-4 py-3 text-left font-medium text-olive">{s.layer}</th>
                        <td className="px-4 py-3 text-oxblood">{s.choice}</td>
                        <td className="px-4 py-3 text-bark">{s.reason}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Section>
            <VineDivider />

            <Section id="gaps" n={11} title="Market gaps and opportunities">
              <ClaimList claims={report.gaps} />
            </Section>

            <Section id="differentiation" n={12} title="Differentiation strategies">
              <ol className="grid gap-4 sm:grid-cols-2">
                {report.differentiation.map((d, i) => (
                  <li key={d.title} className="card relative p-5 pl-12">
                    <span className="absolute left-4 top-4 font-display text-2xl italic text-powder">{i + 1}</span>
                    <h3 className="text-xl leading-snug">{d.title}</h3>
                    <p className="mt-2 text-sm text-bark">{d.rationale.text} <Cites ids={d.rationale.source_ids} /></p>
                    <div className="mt-2"><LabelBadge label={d.rationale.label} /></div>
                  </li>
                ))}
              </ol>
            </Section>

            <Section id="mvp" n={13} title="Recommended MVP" aside={<LabelBadge label="INFERRED" />}>
              <p className="max-w-3xl text-lg leading-relaxed text-bark">{report.mvp.summary}</p>
              <div className="mt-5 grid gap-5 md:grid-cols-3">
                <ListCard title="In the first version" items={report.mvp.features} tone="oxblood" />
                <ListCard title="Not yet" items={report.mvp.out_of_scope} tone="taupe" />
                <ListCard title="Architecture" items={report.mvp.architecture} tone="olive" />
              </div>
            </Section>

            <Section id="roadmap" n={14} title="Development roadmap" aside={<LabelBadge label="INFERRED" />}>
              <ol className="relative space-y-6 border-l border-dashed border-taupe pl-6">
                {report.roadmap.map((p) => (
                  <li key={p.phase} className="relative">
                    <span className="absolute -left-[1.85rem] top-1.5 h-3 w-3 rounded-full border-2 border-ivory bg-clay" aria-hidden="true" />
                    <div className="flex flex-wrap items-baseline gap-3">
                      <h3 className="text-xl">{p.phase}</h3>
                      <span className="hand text-lg">{p.duration}</span>
                    </div>
                    <ul className="mt-1 list-disc space-y-0.5 pl-5 text-sm text-bark">{p.items.map((x) => <li key={x}>{x}</li>)}</ul>
                  </li>
                ))}
              </ol>
            </Section>
            <VineDivider />

            <Section id="risks" n={15} title="Potential risks">
              <ul className="space-y-3">
                {report.risks.map((r) => (
                  <li key={r.risk} className="card grid gap-2 p-4 sm:grid-cols-[1fr_auto]">
                    <div>
                      <p className="font-medium text-oxblood">{r.risk}</p>
                      <p className="mt-1 text-sm text-bark"><span className="text-olive">Mitigation:</span> {r.mitigation}</p>
                    </div>
                    <div className="flex items-start gap-2 sm:flex-col sm:items-end">
                      <Pill tone={levelTone(r.severity)}>{r.severity}</Pill>
                      <LabelBadge label={r.label} />
                    </div>
                  </li>
                ))}
              </ul>
            </Section>

            <Section id="assessment" n={16} title="Final assessment">
              <div className="card border-l-4 border-l-oxblood p-5">
                <ClaimList claims={report.final_assessment} />
              </div>
            </Section>
            <VineDivider />

            <Section id="scores" title="Scores and methodology">
              <div className="grid gap-4 md:grid-cols-2">
                {report.scores.map((s) => <ScoreMethod key={s.key} s={s} />)}
              </div>
            </Section>

            <Section id="limitations" title="Search coverage and limitations">
              <div className="overflow-x-auto rounded-[3px] border border-sand/70 bg-cream">
                <table className="w-full min-w-[32rem] text-sm">
                  <caption className="sr-only">Which research sources were searched</caption>
                  <thead>
                    <tr className="bg-chalk/40 text-left text-moss">
                      <th scope="col" className="px-4 py-2.5 font-medium">Source</th>
                      <th scope="col" className="px-4 py-2.5 font-medium">Status</th>
                      <th scope="col" className="px-4 py-2.5 font-medium">Queries ok / failed</th>
                      <th scope="col" className="px-4 py-2.5 font-medium">Results kept</th>
                    </tr>
                  </thead>
                  <tbody>
                    {lim.providers.map((p) => (
                      <tr key={p.provider} className="border-t border-sand/50">
                        <th scope="row" className="px-4 py-2.5 text-left font-medium text-oxblood">{p.label}</th>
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
              <ul className="mt-4 space-y-1.5 text-sm text-bark">
                {lim.notes.map((n) => (
                  <li key={n} className="flex gap-2"><FlaskConical className="mt-0.5 h-4 w-4 shrink-0 text-taupe" aria-hidden="true" />{n}</li>
                ))}
              </ul>
              <p className="mt-3 text-xs text-olive">Retrieved {new Date(lim.retrieved_at).toLocaleString()}.</p>
              <Details summary={`Every search we ran (${lim.searches.length})`}>
                <ul className="space-y-1 text-xs">
                  {lim.searches.map((s, i) => (
                    <li key={i} className="flex flex-wrap gap-x-3">
                      <span className="w-28 text-olive">{s.provider.replace('_', ' ')}</span>
                      <span className="text-bark">“{s.query}”</span>
                      <span className={s.status === 'ok' ? 'text-olive' : 'text-clay'}>
                        {s.status === 'ok' ? `${s.result_count} results` : s.status}{s.error ? `: ${s.error}` : ''}
                      </span>
                    </li>
                  ))}
                </ul>
              </Details>
              {report.validation.length > 0 && (
                <Details summary={`Evidence checks that changed this report (${report.validation.length})`}>
                  <ul className="space-y-1.5 text-xs text-bark">
                    {report.validation.map((v, i) => (
                      <li key={i}><Pill tone={v.severity === 'error' ? 'clay' : 'sand'}>{v.severity}</Pill> {v.message}</li>
                    ))}
                  </ul>
                </Details>
              )}
            </Section>

            <Section id="sources" title="Sources">
              {report.sources.length ? (
                <ol className="space-y-2.5 text-sm">
                  {report.sources.map((s) => (
                    <li key={s.id} id={`src-${s.id}`} className="grid scroll-mt-24 grid-cols-[2.5rem_1fr] gap-2 rounded-[2px] target:bg-powder/20">
                      <span className="font-mono text-xs font-medium text-oxblood">{s.id}</span>
                      <div className="min-w-0">
                        <ExtLink href={s.url} className="break-words">{s.title}</ExtLink>
                        <p className="text-xs text-olive">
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
            </Section>
          </div>
        </div>
      </article>
    </SourcesContext.Provider>
  )
}

function ListCard({ title, items, tone }: { title: string; items: string[]; tone: 'oxblood' | 'taupe' | 'olive' }) {
  const bar = { oxblood: 'border-t-oxblood', taupe: 'border-t-taupe', olive: 'border-t-olive' }[tone]
  return (
    <div className={`card border-t-2 p-5 ${bar}`}>
      <p className="eyebrow mb-2">{title}</p>
      <ul className="space-y-1.5 text-sm text-bark">
        {items.map((x) => <li key={x} className="flex gap-2"><span className="text-powder" aria-hidden="true">✿</span>{x}</li>)}
      </ul>
    </div>
  )
}

function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="card-chalk flex items-start gap-3 p-5 text-sm text-bark">
      <LabelBadge label="NOT_FOUND" className="mt-0.5" />
      <p>{children}</p>
    </div>
  )
}
