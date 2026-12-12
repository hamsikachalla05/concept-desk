import { ArrowRight, BookOpen, Code2, Package, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { LabelLegend } from '../components/Evidence'
import demo from '../data/demo-report.json'
import type { Report } from '../lib/types'

const demoReport = demo as unknown as Report

const PROMPTS = [
  'A marketplace for renting camera gear between neighbours',
  'An AI tutor that explains maths mistakes from a photo of homework',
  'A sensor that tells you when your houseplants need water',
]

export default function Landing() {
  return (
    <>
      <Hero />
      <TryIt />
      <ReportCovers />
      <HowItWorks />
      <Evidence />
    </>
  )
}

function Hero() {
  return (
    <section className="mx-auto flex max-w-5xl flex-col items-center gap-6 px-4 pb-10 pt-12 text-center sm:px-6">
      <p className="note-lg text-secondary">Evidence-first idea research</p>
      <h1 className="max-w-3xl text-balance text-display-sm sm:text-display-lg">
        A calm workspace for <span className="text-secondary">early ideas</span> &amp; honest research.
      </h1>
      <p className="max-w-2xl text-pretty text-body-lg text-ink-muted">
        Bring a research question, a thesis hunch or a weekend app idea. Concept Desk gathers existing products, GitHub repositories and
        academic papers, so you can test your idea against real, cited evidence.
      </p>
      <div className="flex flex-wrap items-center justify-center gap-4 pt-2">
        <Link to="/new" className="btn-accent px-6 py-3">
          Explore an idea <Sparkles className="h-[18px] w-[18px]" aria-hidden="true" />
        </Link>
        <Link to="/example" className="btn-outline px-6 py-3">View example report</Link>
      </div>
    </section>
  )
}

function TryIt() {
  const [title, setTitle] = useState('')
  const nav = useNavigate()
  const go = (t: string) => nav('/new', { state: { title: t } })
  return (
    <section aria-labelledby="try-h" className="mx-auto max-w-5xl px-4 pb-10 sm:px-6">
      <form onSubmit={(e) => { e.preventDefault(); go(title) }} className="panel flex flex-col gap-4 p-6 sm:p-8">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 id="try-h" className="text-headline-md">Start with one sentence</h2>
          <span className="note text-primary">no sign-up needed</span>
        </div>
        <label htmlFor="try-title" className="sr-only">Your idea in a sentence</label>
        <div className="flex flex-col gap-3 sm:flex-row">
          <input id="try-title" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={120}
            placeholder="e.g. An app that turns lecture recordings into flashcards" className="field flex-1" />
          <button type="submit" className="btn-primary">Continue <ArrowRight className="h-4 w-4" aria-hidden="true" /></button>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-body-sm">
          <span className="text-ink-muted">Or try:</span>
          {PROMPTS.map((p) => (
            <button key={p} type="button" onClick={() => go(p)}
              className="rounded-full border border-line bg-surface px-3 py-1 text-left text-ink-muted transition-colors duration-150 hover:border-primary hover:text-primary">
              {p}
            </button>
          ))}
        </div>
      </form>
    </section>
  )
}

function ReportCovers() {
  const r = demoReport
  const direct = r.competitors.filter((c) => c.kind === 'direct').length
  const cards = [
    { n: '01', title: 'Existing products', tone: 'text-secondary', Icon: Package,
      body: 'Who already solves this, and where do people still get stuck?',
      found: `${r.competitors.length} products found, ${direct} of them direct competitors.` },
    { n: '02', title: 'Open-source code', tone: 'text-tertiary', Icon: Code2,
      body: 'Which open-source projects could you build on instead of starting from zero?',
      found: `${r.open_source.length} relevant repositories, with stars, language and activity.` },
    { n: '03', title: 'Academic papers', tone: 'text-warning', Icon: BookOpen,
      body: 'What has already been studied, and which claims still lack evidence?',
      found: `${r.research.length} papers, sorted into directly related and background.` },
  ]
  const [active, setActive] = useState(0)
  return (
    <section aria-labelledby="covers-h" className="mx-auto max-w-5xl px-4 pb-14 sm:px-6">
      <div className="panel flex flex-col gap-6 p-6 sm:p-8">
        <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-center">
          <div>
            <h2 id="covers-h" className="text-headline-md">What a report covers</h2>
            <p className="text-body-sm text-ink-muted">Select a card to see what the example report found. It uses fictional demo data.</p>
          </div>
          <Link to="/example" className="note shrink-0 text-primary hover:underline">Open the example ↘</Link>
        </div>
        <div className="grid grid-cols-1 items-stretch gap-4 md:grid-cols-3">
          {cards.map((c, i) => {
            const on = active === i
            return (
              <button key={c.n} type="button" aria-pressed={on} onClick={() => setActive(i)}
                className={`card card-lift flex h-full flex-col justify-between gap-4 p-6 text-left ${on ? 'border-2 border-primary' : ''}`}>
                <span className="flex flex-col gap-2">
                  <span className="flex items-center justify-between">
                    <span className={`note-lg ${c.tone}`}>{c.n}</span>
                    <c.Icon className={`h-5 w-5 ${c.tone}`} aria-hidden="true" />
                  </span>
                  <span className="font-display text-title-lg text-ink">{c.title}</span>
                  <span className="text-body-sm text-ink-muted">{c.body}</span>
                </span>
                <span className={`note border-t border-line pt-2 ${c.tone} ${on ? '' : 'invisible'}`} aria-hidden={!on}>↳ {c.found}</span>
              </button>
            )
          })}
        </div>
      </div>
    </section>
  )
}

const STEPS = [
  { n: '1. Write it down', tone: 'text-secondary', title: 'No polished pitch needed', body: 'A working title and a short description are enough. Add the problem, audience and approach if you have them.' },
  { n: '2. Research', tone: 'text-primary', title: 'Real sources, clearly labelled', body: 'We search the web, GitHub, OpenAlex and Semantic Scholar, check every claim against its source, and say plainly when evidence is thin.' },
  { n: '3. Keep it on My Desk', tone: 'text-tertiary', title: 'Private to this browser', body: 'Revisit reports, run them again, download a PDF, or delete everything whenever you like.' },
]

function HowItWorks() {
  return (
    <section id="how" aria-labelledby="how-h" className="mx-auto max-w-5xl scroll-mt-20 px-4 pb-16 sm:px-6">
      <h2 id="how-h" className="sr-only">How it works</h2>
      <ol className="grid grid-cols-1 gap-8 border-t border-line pt-8 md:grid-cols-3">
        {STEPS.map((s) => (
          <li key={s.n} className="flex flex-col gap-1.5">
            <span className={`note-lg ${s.tone}`}>{s.n}</span>
            <h3 className="font-display text-title-lg">{s.title}</h3>
            <p className="text-body-sm text-ink-muted">{s.body}</p>
          </li>
        ))}
      </ol>
    </section>
  )
}

const PRINCIPLES = [
  ['Sources first', 'Real results are retrieved before a word is written. The language model can only cite what was found.'],
  ['Every claim labelled', 'Verified, inferred, unverified or not found, so you know how much weight each sentence can bear.'],
  ['Failures disclosed', 'If a search service is down or not configured, the report says so instead of filling the gap with guesses.'],
  ['Never “original”', 'A report says no close matches were found among the sources searched, never that something has not been built.'],
]

function Evidence() {
  return (
    <section id="evidence" aria-labelledby="ev-h" className="scroll-mt-20 border-y border-line bg-surface-low">
      <div className="mx-auto grid max-w-5xl gap-10 px-4 py-14 sm:px-6 md:grid-cols-2">
        <div>
          <p className="note-lg text-secondary">How evidence is labelled</p>
          <h2 id="ev-h" className="mt-1 text-headline-lg">A useful report says what it doesn't know.</h2>
          <p className="mt-4 text-body-md text-ink-muted">
            Concept Desk keeps an evidence registry for every analysis and checks each claim against it before you see it. An honest,
            incomplete report is worth more than a convincing one that is quietly made up.
          </p>
          <div className="mt-6"><LabelLegend single /></div>
        </div>
        <ul className="grid content-start gap-4 sm:grid-cols-2">
          {PRINCIPLES.map(([t, b]) => (
            <li key={t} className="card p-5">
              <h3 className="font-display text-title-lg">{t}</h3>
              <p className="mt-1 text-body-sm text-ink-muted">{b}</p>
            </li>
          ))}
        </ul>
        <div className="flex flex-wrap items-center gap-4 md:col-span-2">
          <Link to="/new" className="btn-accent">Explore an idea <ArrowRight className="h-4 w-4" aria-hidden="true" /></Link>
          <Link to="/example" className="btn-secondary">Read the example report</Link>
        </div>
      </div>
    </section>
  )
}
