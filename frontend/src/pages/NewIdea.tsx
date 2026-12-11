import { ArrowRight, CircleAlert, Info, LoaderCircle, ShieldCheck } from 'lucide-react'
import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { Sparkle } from '../components/Botanicals'
import { api, ApiError } from '../lib/api'
import { CATEGORIES, type Category, type Health, type IdeaIn } from '../lib/types'

const DRAFT_KEY = 'concept-desk:draft'

type Form = { title: string; description: string; problem: string; audience: string; solution: string; category: Category; tech_preferences: string }
const EMPTY: Form = { title: '', description: '', problem: '', audience: '', solution: '', category: 'software', tech_preferences: '' }

const LIMITS = { title: [3, 120], description: [20, 2000], problem: [0, 1000], audience: [0, 500], solution: [0, 1000], tech_preferences: [0, 300] } as const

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
      if (prefill) return { ...(saved ?? EMPTY), title: prefill.slice(0, 120) }
      return saved ?? EMPTY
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
    setTouched({ title: true, description: true, problem: true, audience: true, solution: true, tech_preferences: true })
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
    <div className="mx-auto max-w-4xl px-5 pb-10 pt-10 sm:px-8 sm:pt-14">
      <div className="mb-8 animate-[fade-up_.5s_ease-out_both]">
        <p className="eyebrow">New entry</p>
        <h1 className="mt-2 text-5xl leading-tight sm:text-6xl">Open the notebook.</h1>
        <p className="mt-3 max-w-xl text-bark">Only the title and a short description are needed. The more you share, the sharper the searches.</p>
      </div>

      <form onSubmit={submit} noValidate className="relative animate-[page-in_.6s_cubic-bezier(.22,1,.36,1)_both]">
        {/* notebook page */}
        <div className="card relative overflow-hidden">
          <div className="absolute inset-y-0 left-8 w-px bg-powder/60 sm:left-14" aria-hidden="true" />
          <div className="absolute inset-y-0 left-3 hidden flex-col justify-around sm:flex" aria-hidden="true">
            {Array.from({ length: 8 }).map((_, i) => <span key={i} className="h-3 w-3 rounded-full border border-sand bg-ivory" />)}
          </div>
          <div className="space-y-8 py-8 pl-12 pr-5 sm:py-10 sm:pl-20 sm:pr-10">
            <Field id="title" label="Idea title" required hint="A name or a one-line pitch." value={form.title} max={120}
              error={touched.title ? errors.title : undefined}>
              <input id="f-title" className="field font-display text-2xl" value={form.title} maxLength={120}
                placeholder="e.g. Lecture-to-flashcards" onChange={(e) => set('title')(e.target.value)}
                onBlur={() => setTouched((t) => ({ ...t, title: true }))} aria-invalid={!!(touched.title && errors.title)}
                aria-describedby="h-title e-title" />
            </Field>

            <Field id="description" label="Describe the idea" required hint="What is it, and what does it do?" value={form.description} max={2000}
              error={touched.description ? errors.description : undefined}>
              <textarea id="f-description" rows={5} className="field field-ruled resize-y" value={form.description} maxLength={2000}
                placeholder="e.g. An app that turns lecture recordings into spaced-repetition flashcards, so students revise from what was actually said in class."
                onChange={(e) => set('description')(e.target.value)} onBlur={() => setTouched((t) => ({ ...t, description: true }))}
                aria-invalid={!!(touched.description && errors.description)} aria-describedby="h-description e-description" />
            </Field>

            <fieldset>
              <legend className="field-label">Category</legend>
              <div className="flex flex-wrap gap-2">
                {CATEGORIES.map((c) => (
                  <label key={c.value} className={`cursor-pointer rounded-[2px] border px-3 py-1.5 text-sm transition-colors has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-oxblood ${form.category === c.value ? 'border-oxblood bg-oxblood text-ivory' : 'border-sand bg-cream text-moss hover:border-clay'}`}>
                    <input type="radio" name="category" value={c.value} checked={form.category === c.value} onChange={() => set('category')(c.value)} className="sr-only" />
                    {c.label}
                  </label>
                ))}
              </div>
            </fieldset>

            <div className="flex items-center gap-3 pt-2" aria-hidden="true">
              <span className="hand text-xl">a little more, if you like</span>
              <span className="h-px flex-1 bg-sand/70" />
            </div>

            <div className="grid gap-8 md:grid-cols-2">
              <Field id="problem" label="Problem being solved" value={form.problem} max={1000} error={touched.problem ? errors.problem : undefined}>
                <textarea id="f-problem" rows={3} className="field resize-y" value={form.problem} maxLength={1000}
                  placeholder="e.g. Students forget most of a lecture within a week and rewriting notes takes hours."
                  onChange={(e) => set('problem')(e.target.value)} aria-describedby="h-problem e-problem" />
              </Field>
              <Field id="audience" label="Intended audience" value={form.audience} max={500} error={touched.audience ? errors.audience : undefined}>
                <textarea id="f-audience" rows={3} className="field resize-y" value={form.audience} maxLength={500}
                  placeholder="e.g. University students in lecture-heavy courses."
                  onChange={(e) => set('audience')(e.target.value)} aria-describedby="h-audience e-audience" />
              </Field>
              <Field id="solution" label="Proposed solution" value={form.solution} max={1000} error={touched.solution ? errors.solution : undefined}>
                <textarea id="f-solution" rows={3} className="field resize-y" value={form.solution} maxLength={1000}
                  placeholder="e.g. Transcribe the recording, pick out key concepts, generate cards and schedule reviews."
                  onChange={(e) => set('solution')(e.target.value)} aria-describedby="h-solution e-solution" />
              </Field>
              <Field id="tech_preferences" label="Technology preferences" value={form.tech_preferences} max={300}
                error={touched.tech_preferences ? errors.tech_preferences : undefined}>
                <input id="f-tech_preferences" className="field" value={form.tech_preferences} maxLength={300}
                  placeholder="e.g. React Native, Python, Whisper" onChange={(e) => set('tech_preferences')(e.target.value)}
                  aria-describedby="h-tech_preferences e-tech_preferences" />
              </Field>
            </div>
          </div>
        </div>

        {(missing.length > 0 || healthErr) && (
          <div className="mt-6 flex gap-3 rounded-[3px] border border-sand bg-paper p-4 text-sm text-bark" role="note">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-olive" aria-hidden="true" />
            {healthErr ? (
              <p>We couldn't reach the research server just now. You can still write your idea; submitting will retry.</p>
            ) : (
              <div>
                <p className="font-medium text-oxblood">Some research sources aren't switched on for this desk.</p>
                <ul className="mt-1 list-disc pl-5">
                  {missing.map((m) => <li key={m.provider}>{m.reason}</li>)}
                </ul>
                <p className="mt-1 text-olive">Your report will say exactly what was and wasn't searched.</p>
              </div>
            )}
          </div>
        )}

        <div className="mt-6 flex gap-3 rounded-[3px] border border-sand bg-paper p-4 text-sm text-bark" role="note" aria-label="Privacy notice">
          <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-olive" aria-hidden="true" />
          <p>
            <span className="font-medium text-oxblood">Before you submit:</span> to research your idea, its text is sent to search services
            and to a language-model provider, and your idea and report are stored on our server, linked to this browser, until you delete
            them or they are removed automatically after 180 days. Please leave out confidential details and personal information.
          </p>
        </div>

        {error && (
          <div role="alert" className="mt-6 flex gap-3 rounded-[3px] border border-clay/50 bg-clay/10 p-4 text-sm text-oxblood">
            <CircleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <p>{error}</p>
          </div>
        )}

        <div className="mt-8 flex flex-wrap items-center justify-between gap-4">
          <p className="hand text-lg">
            <Sparkle className="mr-1 inline h-3 w-3 text-powder" /> research usually takes under a minute
          </p>
          <div className="flex gap-3">
            <button type="button" className="btn-ghost" onClick={() => { setForm(EMPTY); setTouched({}) }}>Clear page</button>
            <button type="submit" className="btn-primary px-6 py-3" disabled={submitting}>
              {submitting ? <><LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" /> Sending to the desk…</> : <>Investigate this idea <ArrowRight className="h-4 w-4" aria-hidden="true" /></>}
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
          {label} {required ? <span className="text-clay" aria-hidden="true">*</span> : <span className="normal-case tracking-normal text-taupe">(optional)</span>}
        </label>
        <span className={`text-xs tabular-nums ${near ? 'text-clay' : 'text-taupe'}`} aria-live={near ? 'polite' : 'off'}>
          {value.length}/{max}
        </span>
      </div>
      {children}
      {hint && <p id={`h-${id}`} className="mt-1 text-xs text-olive">{hint}</p>}
      <p id={`e-${id}`} className="mt-1 min-h-0 text-sm text-clay" role={error ? 'alert' : undefined}>{error}</p>
    </div>
  )
}
