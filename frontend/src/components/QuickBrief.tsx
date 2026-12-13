import { ArrowRight } from 'lucide-react'
import type { ReactNode } from 'react'
import type { Brief, BriefItem, BriefKind, Report } from '../lib/types'
import { CitedText } from './Assessment'
import { Cites, ExtLink } from './Evidence'

/** How sure a line is, in words. Kept small: the text matters, not the tag. */
export const KIND_TEXT: Record<BriefKind, string> = {
  evidence: 'Evidence',
  inference: 'Inference',
  assumption: 'Assumption',
  missing: 'Missing evidence',
  action: 'Next step',
}
const KIND_TONE: Record<BriefKind, string> = {
  evidence: 'text-tertiary-ink',
  inference: 'text-secondary-ink',
  assumption: 'text-warning-ink',
  missing: 'text-warning-ink',
  action: 'text-primary',
}

function Kind({ kind }: { kind: BriefKind }) {
  return <span className={`mr-2 align-[0.1em] text-[0.65rem] font-semibold uppercase tracking-wider ${KIND_TONE[kind]}`}>{KIND_TEXT[kind]}</span>
}

function Line({ item, lead = false }: { item: BriefItem; lead?: boolean }) {
  const inText = new Set(item.text.match(/\bS\d{1,3}\b/g) ?? [])
  return (
    <p className={lead ? 'text-pretty text-body-lg leading-relaxed text-ink' : 'text-pretty leading-relaxed text-ink'}>
      <Kind kind={item.kind} />{' '}
      <CitedText text={item.text} /> <Cites ids={item.source_ids.filter((i) => !inText.has(i))} />
    </p>
  )
}

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="border-t border-line py-6 first:border-t-0 first:pt-0">
      <h2 className="mb-2.5 text-title-lg text-primary">{title}</h2>
      {children}
    </section>
  )
}

const LENS_TEXT: Record<Brief['lens'], string> = {
  research: 'Read as a research proposal: prior work and method come first.',
  commercial: 'Read as a product idea: differentiation and feasibility come first.',
  hardware: 'Read as a hardware idea: building and testing it come first.',
  impact: 'Read as a social-impact idea: reach and delivery come first.',
}

/** The Quick Brief: the decision-relevant findings of a saved report, built by fixed rules on the server. */
export function QuickBrief({ report, brief, onDeep }: { report: Report; brief: Brief; onDeep: () => void }) {
  const cited = new Set<string>()
  for (const x of [...brief.conclusion, brief.similar, brief.differentiation, brief.challenge, ...brief.feasibility, ...brief.gaps, ...brief.next_steps]) {
    if (!x) continue
    x.source_ids.forEach((i) => cited.add(i))
    ;(x.text.match(/\bS\d{1,3}\b/g) ?? []).forEach((i) => cited.add(i))
  }
  brief.closest.forEach((m) => cited.add(m.source_id))
  const sources = report.sources.filter((s) => cited.has(s.id))

  return (
    <div className="mx-auto max-w-3xl" aria-label="Quick Brief">
      <p className="mb-6 text-body-sm text-ink-muted">
        {LENS_TEXT[brief.lens]} About three minutes to read. No scores or ratings: each line says whether it rests on evidence, an
        inference or an assumption, or marks evidence that is missing.
        {brief.from_older_fields && ' This report was made before the brief existed, so parts of it come from older fields.'}
      </p>

      <Part title="Key finding">
        <div className="space-y-2 border-l-4 border-l-primary pl-4">
          {brief.conclusion.map((x) => <Line key={x.text} item={x} lead />)}
        </div>
      </Part>

      {brief.similar && (
        <Part title="Does something similar exist?">
          <Line item={brief.similar} />
        </Part>
      )}

      {brief.closest.length > 0 && (
        <Part title="Closest existing work">
          <ol className="space-y-3">
            {brief.closest.map((m) => (
              <li key={m.source_id} className="grid grid-cols-[1.5rem_1fr] gap-x-2">
                <span className="font-display text-lg leading-6 text-secondary">{brief.closest.indexOf(m) + 1}</span>
                <div className="min-w-0">
                  <p className="font-medium text-ink">
                    <ExtLink href={m.url}>{m.name}</ExtLink> <Cites ids={[m.source_id]} />
                  </p>
                  <p className="text-body-sm text-ink-muted">{m.type} · {m.closeness}</p>
                  {m.what && <p className="mt-0.5 text-body-sm text-ink">{m.what}</p>}
                </div>
              </li>
            ))}
          </ol>
        </Part>
      )}

      {brief.differentiation && (
        <Part title="Strongest potential differentiation">
          <Line item={brief.differentiation} />
        </Part>
      )}

      {brief.feasibility.length > 0 && (
        <Part title="Is it feasible?">
          <ul className="space-y-2">{brief.feasibility.map((x) => <li key={x.text}><Line item={x} /></li>)}</ul>
        </Part>
      )}

      {(brief.challenge || brief.gaps.length > 0) && (
        <Part title="Biggest unresolved challenge">
          {brief.challenge && <div className="panel-warning rounded-lg p-4"><Line item={brief.challenge} /></div>}
          {brief.gaps.length > 0 && (
            <>
              <p className="note mb-1.5 mt-4 text-secondary">Other evidence gaps</p>
              <ul className="space-y-1.5 text-body-sm">{brief.gaps.map((x) => <li key={x.text}><Line item={x} /></li>)}</ul>
            </>
          )}
        </Part>
      )}

      {brief.next_steps.length > 0 && (
        <Part title="What to do next">
          <ol className="space-y-2.5">
            {brief.next_steps.map((x, i) => (
              <li key={x.text} className="grid grid-cols-[1.5rem_1fr] gap-x-2">
                <span className="font-display text-lg leading-6 text-secondary">{i + 1}</span>
                <p className="text-pretty leading-relaxed text-ink"><CitedText text={x.text} /> <Cites ids={x.source_ids.filter((id) => !x.text.includes(id))} /></p>
              </li>
            ))}
          </ol>
        </Part>
      )}

      <Part title="Research coverage">
        <p className="text-body-sm text-ink-muted">{brief.coverage}</p>
        {brief.coverage_notes.length > 0 && (
          <ul className="mt-1.5 list-disc space-y-1 pl-5 text-body-sm text-ink-muted">{brief.coverage_notes.map((n) => <li key={n}>{n}</li>)}</ul>
        )}
        {sources.length > 0 && (
          <details className="group mt-3">
            <summary className="cursor-pointer text-body-sm font-medium text-ink-muted hover:text-primary">Sources cited in this brief ({sources.length})</summary>
            <ol className="mt-2 space-y-1.5 text-body-sm">
              {sources.map((s) => (
                <li key={s.id} id={`src-${s.id}`} className="cite-flash grid scroll-mt-24 grid-cols-[3rem_1fr] gap-2 rounded-sm px-1">
                  <span className="font-mono text-mono-md text-primary">[{s.id}]</span>
                  <ExtLink href={s.url} className="break-words">{s.title}</ExtLink>
                </li>
              ))}
            </ol>
          </details>
        )}
      </Part>

      <div className="no-print mt-2 border-t border-line pt-6">
        <button type="button" className="btn-secondary btn-sm" onClick={onDeep}>
          Read the Deep Research <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </button>
        <p className="mt-2 text-body-sm text-ink-muted">Every source, comparison, paper, repository and recommendation. Same report: nothing is searched again.</p>
      </div>
    </div>
  )
}
