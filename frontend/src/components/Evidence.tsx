import { CircleHelp, CircleSlash, ExternalLink, Feather, ShieldCheck } from 'lucide-react'
import { createContext, useContext, useId, useState } from 'react'
import type { Claim, Confidence, EvidenceLabel, Source } from '../lib/types'

export const SourcesContext = createContext<Map<string, Source>>(new Map())

const LABELS: Record<EvidenceLabel, { text: string; cls: string; Icon: typeof ShieldCheck; help: string }> = {
  VERIFIED: { text: 'Verified', cls: 'border-olive/50 bg-olive/10 text-olive', Icon: ShieldCheck, help: 'Directly supported by retrieved source material.' },
  INFERRED: { text: 'Inferred', cls: 'border-sage/60 bg-sage/10 text-[#6b5f22]', Icon: Feather, help: 'A reasonable interpretation of the evidence, or engineering judgement.' },
  UNVERIFIED: { text: 'Unverified', cls: 'border-clay/50 bg-clay/10 text-clay', Icon: CircleHelp, help: 'Not enough evidence to confirm.' },
  NOT_FOUND: { text: 'Not found', cls: 'border-plum/40 bg-plum/10 text-plum', Icon: CircleSlash, help: 'Nothing relevant in the sources searched. Not proof that it does not exist.' },
}

export function LabelBadge({ label, className = '' }: { label: EvidenceLabel; className?: string }) {
  const l = LABELS[label]
  return (
    <span
      title={l.help}
      className={`inline-flex shrink-0 self-start whitespace-nowrap items-center gap-1 rounded-[2px] border px-1.5 py-[1px] text-[0.66rem] font-medium uppercase tracking-[0.1em] ${l.cls} ${className}`}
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
        className="mx-0.5 inline-flex items-center rounded-[2px] bg-powder/25 px-1 font-mono text-[0.68rem] font-medium text-oxblood no-underline hover:bg-powder/50"
      >
        {id}
      </a>
      {open && (
        <span
          id={pid}
          role="tooltip"
          className="absolute bottom-full left-1/2 z-30 mb-2 block w-72 -translate-x-1/2 animate-[fade-up_.2s_ease-out] rounded-[3px] border border-sand bg-cream p-3 text-left text-xs leading-snug text-moss shadow-[var(--shadow-lift)]"
        >
          <span className="block font-medium text-oxblood">{src.title}</span>
          <span className="mt-1 block truncate text-olive">{src.url}</span>
          <span className="mt-1.5 block text-[0.7rem] uppercase tracking-wider text-taupe">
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
        <p className="leading-relaxed text-bark">
          {claim.text} <Cites ids={claim.source_ids} />
        </p>
        {claim.note && <p className="mt-0.5 text-xs italic text-olive">Note: {claim.note}</p>}
      </div>
    </li>
  )
}

export function ClaimList({ claims, compact }: { claims: Claim[]; compact?: boolean }) {
  return (
    <ul className="divide-y divide-sand/50">
      {claims.map((c, i) => (
        <ClaimLine key={i} claim={c} compact={compact} />
      ))}
    </ul>
  )
}

export function ConfidenceDots({ level }: { level: Confidence }) {
  const n = level === 'high' ? 3 : level === 'medium' ? 2 : 1
  return (
    <span className="inline-flex items-center gap-1.5 text-xs text-olive" aria-label={`Confidence: ${level}`}>
      <span className="inline-flex gap-0.5" aria-hidden="true">
        {[1, 2, 3].map((i) => (
          <span key={i} className={`h-1.5 w-1.5 rounded-full ${i <= n ? 'bg-oxblood' : 'bg-chalk'}`} />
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
          <dd className="text-sm text-moss">{LABELS[k].help}</dd>
        </div>
      ))}
    </dl>
  )
}
