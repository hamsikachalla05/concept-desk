import { CircleHelp, CircleSlash, ExternalLink, Feather, ShieldCheck } from 'lucide-react'
import { createContext, useContext, useId, useState } from 'react'
import type { Claim, Confidence, EvidenceLabel, Source } from '../lib/types'

export const SourcesContext = createContext<Map<string, Source>>(new Map())

const LABELS: Record<EvidenceLabel, { text: string; cls: string; Icon: typeof ShieldCheck; help: string }> = {
  VERIFIED: { text: 'Verified', cls: 'border-primary/25 bg-primary-soft text-primary', Icon: ShieldCheck, help: 'Directly supported by retrieved source material.' },
  INFERRED: { text: 'Inferred', cls: 'border-tertiary/25 bg-tertiary-soft text-tertiary-ink', Icon: Feather, help: 'A reasonable interpretation of the evidence, or engineering judgement.' },
  UNVERIFIED: { text: 'Unverified', cls: 'border-warning/30 bg-warning-soft text-warning-ink', Icon: CircleHelp, help: 'Not enough evidence to confirm.' },
  NOT_FOUND: { text: 'Not found', cls: 'border-line bg-surface-mid text-ink-muted', Icon: CircleSlash, help: 'Nothing relevant in the sources searched. Not proof that it does not exist.' },
}

export function LabelBadge({ label, className = '' }: { label: EvidenceLabel; className?: string }) {
  const l = LABELS[label]
  return (
    <span
      title={l.help}
      className={`inline-flex shrink-0 self-start whitespace-nowrap items-center gap-1 rounded-full border px-2 py-[1px] text-[0.66rem] font-medium uppercase tracking-[0.08em] ${l.cls} ${className}`}
    >
      <l.Icon className="h-3 w-3" aria-hidden="true" />
      {l.text}
    </span>
  )
}

export function Cite({ id }: { id: string }) {
  const sources = useContext(SourcesContext)
  const src = sources.get(id)
  const [open, setOpen] = useState(false)
  const pid = useId()
  if (!src) return null
  return (
    <span className="relative inline-block" onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}>
      <a
        href={`#src-${id}`}
        aria-describedby={open ? pid : undefined}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        className="mx-0.5 inline-flex items-center font-mono text-mono-md text-primary no-underline hover:underline"
      >
        [{id}]
      </a>
      {open && (
        <span
          id={pid}
          role="tooltip"
          className="absolute bottom-full left-1/2 z-30 mb-2 block w-72 -translate-x-1/2 animate-[fade-up_.2s_ease-out] rounded-lg border border-line bg-surface p-3 text-left text-xs leading-snug text-ink-muted shadow-[var(--shadow-lift)]"
        >
          <span className="block font-medium text-primary">{src.title}</span>
          <span className="mt-1 block truncate text-ink-muted">{src.url}</span>
          <span className="mt-1.5 block text-[0.7rem] uppercase tracking-wider text-muted">
            {src.provider.replace('_', ' ')} · {src.verification}
          </span>
        </span>
      )}
    </span>
  )
}

export function Cites({ ids }: { ids: string[] }) {
  if (!ids.length) return null
  return (
    <span className="whitespace-nowrap">
      {ids.map((id) => (
        <Cite key={id} id={id} />
      ))}
    </span>
  )
}

export function ClaimLine({ claim, compact = false }: { claim: Claim; compact?: boolean }) {
  return (
    <li className={`flex flex-col gap-1.5 sm:flex-row sm:gap-3 ${compact ? 'py-1.5' : 'py-2.5'}`}>
      <LabelBadge label={claim.label} className="mt-[3px]" />
      <div className="min-w-0">
        <p className="leading-relaxed text-ink">
          {claim.text} <Cites ids={claim.source_ids} />
        </p>
        {claim.note && <p className="mt-0.5 text-xs italic text-ink-muted">Note: {claim.note}</p>}
      </div>
    </li>
  )
}

export function ClaimList({ claims, compact }: { claims: Claim[]; compact?: boolean }) {
  return (
    <ul className="divide-y divide-line">
      {claims.map((c, i) => (
        <ClaimLine key={i} claim={c} compact={compact} />
      ))}
    </ul>
  )
}

export function ConfidenceDots({ level }: { level: Confidence }) {
  const n = level === 'high' ? 3 : level === 'medium' ? 2 : 1
  return (
    <span className="inline-flex items-center gap-1.5 text-xs text-ink-muted" aria-label={`Confidence: ${level}`}>
      <span className="inline-flex gap-0.5" aria-hidden="true">
        {[1, 2, 3].map((i) => (
          <span key={i} className={`h-1.5 w-1.5 rounded-full ${i <= n ? 'bg-primary' : 'bg-surface-mid'}`} />
        ))}
      </span>
      {level} confidence
    </span>
  )
}

export function ExtLink({ href, children, className = '' }: { href: string; children: React.ReactNode; className?: string }) {
  const safe = /^https?:\/\//i.test(href) ? href : undefined
  if (!safe) return <span className={className}>{children}</span>
  return (
    <a href={safe} target="_blank" rel="noopener noreferrer nofollow" className={`link inline-flex items-center gap-1 ${className}`}>
      {children}
      <ExternalLink className="h-3 w-3 shrink-0" aria-hidden="true" />
      <span className="sr-only">(opens in a new tab)</span>
    </a>
  )
}

export function LabelLegend({ single = false }: { single?: boolean }) {
  return (
    <dl className={`grid gap-3 ${single ? '' : 'sm:grid-cols-2'}`}>
      {(Object.keys(LABELS) as EvidenceLabel[]).map((k) => (
        <div key={k} className="flex items-start gap-2.5">
          <dt>
            <LabelBadge label={k} />
          </dt>
          <dd className="text-sm text-ink-muted">{LABELS[k].help}</dd>
        </div>
      ))}
    </dl>
  )
}
