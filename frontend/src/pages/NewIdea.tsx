import { ArrowRight, CircleAlert, Info, LoaderCircle, ShieldCheck } from 'lucide-react'
import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import PdfImport, { type DraftValues } from '../components/PdfImport'
import { api, ApiError } from '../lib/api'
import { CATEGORIES, type Category, type Health, type IdeaIn } from '../lib/types'

const DRAFT_KEY = 'concept-desk:draft'

type Form = { title: string; description: string; problem: string; audience: string; solution: string; category: Category; tech_preferences: string; pdf_notes: string }
const EMPTY: Form = { title: '', description: '', problem: '', audience: '', solution: '', category: 'software', tech_preferences: '', pdf_notes: '' }

const LIMITS = { title: [3, 120], description: [20, 2000], problem: [0, 1000], audience: [0, 500], solution: [0, 1000], tech_preferences: [0, 300], pdf_notes: [0, 3000] } as const

export function validate(f: Form): Partial<Record<keyof Form, string>> {
  const e: Partial<Record<keyof Form, string>> = {}
  if (f.title.trim().length < 3) e.title = 'Give your idea a title of at least 3 characters.'
  if (f.description.trim().length < 20) e.description = 'Describe it in at least 20 characters, a sentence or two is plenty.'
  for (const [k, [, max]] of Object.entries(LIMITS)) {
    if (f[k as keyof Form].length > max) e[k as keyof Form] = `Keep this under ${max} characters.`
  }
  return e
}

export default function NewIdea() {
  const nav = useNavigate()
  const loc = useLocation()
  const [form, setForm] = useState<Form>(() => {
    const prefill = (loc.state as { title?: string } | null)?.title
    try {
      const saved = JSON.parse(localStorage.getItem(DRAFT_KEY) ?? 'null') as Form | null
      if (prefill) return { ...EMPTY, ...(saved ?? {}), title: prefill.slice(0, 120) }
      return { ...EMPTY, ...(saved ?? {}) }
    } catch {
      return { ...EMPTY, title: prefill ?? '' }
    }
  })
  const [touched, setTouched] = useState<Partial<Record<keyof Form, boolean>>>({})
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [health, setHealth] = useState<Health | null>(null)
  const [healthErr, setHealthErr] = useState(false)

  useEffect(() => {
    api.health().then(setHealth).catch(() => setHealthErr(true))
  }, [])
  useEffect(() => {
    localStorage.setItem(DRAFT_KEY, JSON.stringify(form))
  }, [form])

  const errors = useMemo(() => validate(form), [form])
  const set = (k: keyof Form) => (v: string) => setForm((f) => ({ ...f, [k]: v }))

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setTouched({ title: true, description: true, problem: true, audience: true, solution: true, tech_preferences: true, pdf_notes: true })
    if (Object.keys(errors).length) {
      document.getElementById(`f-${Object.keys(errors)[0]}`)?.focus()
      return
    }
    setSubmitting(true)
    setError(null)
    const body: IdeaIn = {
      title: form.title.trim(),
      description: form.description.trim(),
      category: form.category,
      problem: form.problem.trim() || null,
      audience: form.audience.trim() || null,
      solution: form.solution.trim() || null,
      tech_preferences: form.tech_preferences.trim() || null,
      pdf_notes: form.pdf_notes.trim() || null,
    }
    try {
      const a = await api.create(body)
      localStorage.removeItem(DRAFT_KEY)
      nav(`/analysis/${a.id}`)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Something went wrong. Please try again.')
      setSubmitting(false)
    }
  }

  const missing = health?.capabilities.filter((c) => !c.available) ?? []

  return (
    <div className="mx-auto w-full max-w-3xl px-4 py-10 sm:px-6 sm:py-12">
      <div className="mb-8 flex flex-col gap-1 border-b border-line pb-6">
        <p className="note-lg text-secondary">New idea</p>
        <h1 className="text-headline-lg">Submit an idea for research</h1>
        <p className="pt-1 text-pretty text-body-md text-ink-muted">
          No polished pitch needed. Only a title and a short description are required; the more context you add, the sharper the
          searches across products, GitHub and academic literature.
        </p>
      </div>

      <form onSubmit={submit} noValidate className="flex flex-col gap-8">
        <PdfImport current={form as DraftValues} onApply={(v) => setForm((f) => ({ ...f, ...v }))} />

        <div className="panel flex flex-col gap-6 p-6 sm:p-8">
          <Field id="title" label="Idea title" required hint="A short, descriptive working title." value={form.title} max={120}
            error={touched.title ? errors.title : undefined}>
            <input id="f-title" className="field" value={form.title} maxLength={120}
              placeholder="e.g. Lecture-to-flashcards" onChange={(e) => set('title')(e.target.value)}
              onBlur={() => setTouched((t) => ({ ...t, title: true }))} aria-invalid={!!(touched.title && errors.title)}
              aria-describedby="h-title e-title" />
          </Field>

          <Field id="description" label="Idea description" required hint="What is it, and what does it do? Include key technical or domain terms so the searches stay focused."
            value={form.description} max={2000} error={touched.description ? errors.description : undefined}>
            <textarea id="f-description" rows={5} className="field resize-y" value={form.description} maxLength={2000}
              placeholder="e.g. An app that turns lecture recordings into spaced-repetition flashcards, so students revise from what was actually said in class."
              onChange={(e) => set('description')(e.target.value)} onBlur={() => setTouched((t) => ({ ...t, description: true }))}
              aria-invalid={!!(touched.description && errors.description)} aria-describedby="h-description e-description" />
          </Field>

          <div>
            <label htmlFor="f-category" className="field-label">Category <span className="text-secondary" aria-hidden="true">*</span></label>
            <select id="f-category" className="field" value={form.category} onChange={(e) => set('category')(e.target.value)} aria-describedby="h-category">
              {CATEGORIES.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
            </select>
            <p id="h-category" className="mt-1 text-body-sm text-ink-muted">Shapes which searches are run and how feasibility is judged.</p>
          </div>
        </div>

        <fieldset className="flex flex-col gap-6 border-t border-line pt-6">
          <legend className="sr-only">Additional context (optional)</legend>
          <div className="flex items-baseline justify-between gap-2" aria-hidden="true">
            <h2 className="text-headline-sm">Additional context</h2>
            <span className="note text-tertiary">Optional · sharpens the search</span>
          </div>
          <Field id="problem" label="Problem being solved" value={form.problem} max={1000} error={touched.problem ? errors.problem : undefined}>
            <textarea id="f-problem" rows={3} className="field resize-y" value={form.problem} maxLength={1000}
              placeholder="e.g. Students forget most of a lecture within a week and rewriting notes takes hours."
              onChange={(e) => set('problem')(e.target.value)} aria-describedby="e-problem" />
          </Field>
          <div className="grid grid-cols-1 gap-6 sm:grid-cols-2">
            <Field id="audience" label="Intended audience" value={form.audience} max={500} error={touched.audience ? errors.audience : undefined}>
              <textarea id="f-audience" rows={3} className="field resize-y" value={form.audience} maxLength={500}
                placeholder="e.g. University students in lecture-heavy courses."
                onChange={(e) => set('audience')(e.target.value)} aria-describedby="e-audience" />
            </Field>
            <Field id="solution" label="Proposed solution" value={form.solution} max={1000} error={touched.solution ? errors.solution : undefined}>
              <textarea id="f-solution" rows={3} className="field resize-y" value={form.solution} maxLength={1000}
                placeholder="e.g. Transcribe the recording, pick out key concepts, generate cards and schedule reviews."
                onChange={(e) => set('solution')(e.target.value)} aria-describedby="e-solution" />
            </Field>
          </div>
          <Field id="tech_preferences" label="Technology preferences" value={form.tech_preferences} max={300}
            error={touched.tech_preferences ? errors.tech_preferences : undefined}>
            <input id="f-tech_preferences" className="field" value={form.tech_preferences} maxLength={300}
              placeholder="e.g. React Native, Python, Whisper" onChange={(e) => set('tech_preferences')(e.target.value)}
              aria-describedby="e-tech_preferences" />
          </Field>
          <Field id="pdf_notes" label="Notes from your PDF" hint="Details from your PDF that fit no other field. Filled when you start from a PDF; edit freely. The research reads these too."
            value={form.pdf_notes} max={3000} error={touched.pdf_notes ? errors.pdf_notes : undefined}>
            <textarea id="f-pdf_notes" rows={5} className="field resize-y" value={form.pdf_notes} maxLength={3000}
              onChange={(e) => set('pdf_notes')(e.target.value)} aria-describedby="h-pdf_notes e-pdf_notes" />
          </Field>
        </fieldset>

        {(missing.length > 0 || healthErr) && (
          <div className="panel flex gap-3 p-4 text-body-sm text-ink-muted" role="note">
            <Info className="mt-0.5 h-[18px] w-[18px] shrink-0 text-primary" aria-hidden="true" />
            {healthErr ? (
              <p>We couldn't reach the research server just now. You can still write your idea; submitting will try again.</p>
            ) : (
              <div>
                <p className="font-medium text-ink">Some research sources are not switched on.</p>
                <ul className="mt-1 list-disc pl-5">
                  {missing.map((m) => <li key={m.provider}>{m.reason}</li>)}
                </ul>
                <p className="mt-1">Your report will say exactly what was and wasn't searched.</p>
              </div>
            )}
          </div>
        )}

        <div className="panel flex items-start gap-3 p-4 text-body-sm text-ink-muted" role="note" aria-label="Privacy notice">
          <ShieldCheck className="mt-0.5 h-[18px] w-[18px] shrink-0 text-primary" aria-hidden="true" />
          <p className="text-pretty">
            <strong className="font-medium text-ink">Privacy notice:</strong> to research your idea, its text is sent to search services
            and to a language-model provider, and your idea and report are stored on our server, linked to this browser, until you delete
            them or they are removed automatically after 180 days. Please leave out confidential details and personal information.
          </p>
        </div>

        {error && (
          <div role="alert" className="flex gap-3 rounded-lg border border-secondary/40 bg-secondary-soft p-4 text-body-sm text-secondary-ink">
            <CircleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <p>{error}</p>
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-4 pt-2">
          <div className="flex items-center gap-2">
            <Link to="/" className="btn-ghost">Cancel</Link>
            <button type="button" className="btn-ghost" onClick={() => { setForm(EMPTY); setTouched({}) }}>Clear form</button>
          </div>
          <div className="flex flex-wrap items-center gap-4">
            <span className="note text-primary">usually takes a minute or two</span>
            <button type="submit" className="btn-accent px-6 py-3" disabled={submitting}>
              {submitting ? <><LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" /> Starting…</> : <>Start research <ArrowRight className="h-[18px] w-[18px]" aria-hidden="true" /></>}
            </button>
          </div>
        </div>
      </form>
    </div>
  )
}

function Field({ id, label, hint, required, value, max, error, children }: {
  id: string; label: string; hint?: string; required?: boolean; value: string; max: number; error?: string; children: ReactNode
}) {
  const near = value.length > max * 0.9
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <label htmlFor={`f-${id}`} className="field-label">
          {label} {required ? <span className="text-secondary" aria-hidden="true">*</span> : <span className="font-normal text-muted">(optional)</span>}
        </label>
        <span className={`font-mono text-mono-sm tabular-nums ${near ? 'text-secondary' : 'text-muted'}`} aria-live={near ? 'polite' : 'off'}>
          {value.length}/{max}
        </span>
      </div>
      {children}
      {hint && <p id={`h-${id}`} className="mt-1 text-body-sm text-ink-muted">{hint}</p>}
      <p id={`e-${id}`} className="mt-1 min-h-0 text-body-sm text-secondary" role={error ? 'alert' : undefined}>{error}</p>
    </div>
  )
}
