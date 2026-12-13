import { Fragment } from 'react'
import type { QualitativeSection, SourceRole } from '../lib/types'
import { Cite } from './Evidence'

const ROLE_TEXT: Record<SourceRole, string> = {
  'direct competitor': 'Direct competitor',
  'partial overlap': 'Partial overlap',
  'transferable research': 'Transferable research',
  background: 'Background',
}
const ROLE_TONE: Record<SourceRole, string> = {
  'direct competitor': 'bg-primary-soft text-primary',
  'partial overlap': 'bg-secondary-soft text-secondary-ink',
  'transferable research': 'bg-tertiary-soft text-tertiary-ink',
  background: 'bg-surface-mid text-ink-muted',
}

/** Text with its source ids ("(S3)", "S3, S4") turned into the usual source tags. */
export function CitedText({ text }: { text: string }) {
  const parts = text.split(/\(?\b(S\d{1,3})\b\)?/g)
  return (
    <>
      {parts.map((p, i) => (i % 2 === 1 ? <Cite key={i} id={p} /> : <Fragment key={i}>{p.replace(/\(\s*[,;]?\s*\)/g, '')}</Fragment>))}
    </>
  )
}

export function SectionCard({ s }: { s: QualitativeSection }) {
  return (
    <article id={`assess-${s.key}`} className="card scroll-mt-24 p-5" aria-labelledby={`assess-${s.key}-h`}>
      <header className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h3 id={`assess-${s.key}-h`} className="text-headline-sm">{s.title}</h3>
        {s.written_by === 'evidence' && <span className="badge bg-warning-soft text-warning-ink">Written from the evidence alone</span>}
      </header>
      <p className="text-pretty leading-relaxed text-ink"><CitedText text={s.assessment} /></p>

      {s.key === 'originality' && (s.proposed || s.demonstrated) && (
        <dl className="mt-4 grid gap-3 sm:grid-cols-2">
          <div className="rounded-lg bg-surface-low p-3">
            <dt className="eyebrow">Proposed contribution</dt>
            <dd className="mt-1 text-body-sm text-ink">{s.proposed || 'Not stated in the submission.'}</dd>
          </div>
          <div className="rounded-lg bg-surface-low p-3">
            <dt className="eyebrow">Demonstrated so far</dt>
            <dd className="mt-1 text-body-sm text-ink">{s.demonstrated || 'Nothing demonstrated yet, according to the submission.'}</dd>
          </div>
        </dl>
      )}

      {s.evidence.length > 0 && (
        <div className="mt-4">
          <p className="note mb-2 text-secondary">Evidence</p>
          <ul className="space-y-2">
            {s.evidence.map((e) => (
              <li key={e.source_id} className="flex flex-wrap items-baseline gap-x-2 gap-y-1 text-body-sm">
                <Cite id={e.source_id} />
                <span className={`badge whitespace-nowrap ${ROLE_TONE[e.role]}`} title={e.role_note ?? undefined}>{ROLE_TEXT[e.role]}</span>
                <span className="text-ink">{e.shows}</span>
                {e.quote_checked && e.quote && <q className="text-ink-muted">{e.quote}</q>}
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="mt-4 grid gap-4 md:grid-cols-2">
        {s.limitations.length > 0 && (
          <div>
            <p className="note mb-1.5 text-secondary">Limitations and uncertainty</p>
            <ul className="list-disc space-y-1 pl-5 text-body-sm text-ink-muted">
              {s.limitations.map((x) => <li key={x}><CitedText text={x} /></li>)}
            </ul>
          </div>
        )}
        {s.recommendations.length > 0 && (
          <div>
            <p className="note mb-1.5 text-secondary">Recommendations</p>
            <ul className="list-disc space-y-1 pl-5 text-body-sm text-ink">
              {s.recommendations.map((x) => <li key={x}><CitedText text={x} /></li>)}
            </ul>
          </div>
        )}
      </div>
    </article>
  )
}

/** The first sentence of each section, linking to it: the report at a glance, without ratings. */
export function AtAGlance({ sections }: { sections: QualitativeSection[] }) {
  return (
    <ul className="space-y-3">
      {sections.map((s) => (
        <li key={s.key}>
          <a href={`#assess-${s.key}`} className="text-body-sm font-semibold text-primary hover:underline">{s.title}</a>
          <p className="text-body-sm text-ink-muted"><CitedText text={(s.assessment.match(/^.*?[.!?](\s|$)/)?.[0] ?? s.assessment).trim()} /></p>
        </li>
      ))}
    </ul>
  )
}
