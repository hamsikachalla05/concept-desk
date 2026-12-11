import { ArrowRight, BookMarked, Compass, FileDown, FlaskConical, FolderGit2, Lightbulb, Microscope, Scale, Search, ShieldCheck } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Fern, FlowerStem, Sparkle, Sprig, VineDivider } from '../components/Botanicals'
import { LabelBadge, LabelLegend } from '../components/Evidence'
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
      <HowItWorks />
      <Capabilities />
      <ExamplePreview />
      <Evidence />
      <FinalCta />
    </>
  )
}

function Hero() {
  return (
    <section className="relative overflow-hidden">
      <div className="mx-auto grid max-w-6xl items-center gap-6 px-5 pb-16 pt-14 sm:px-8 md:grid-cols-[1.25fr_1fr] md:pb-24 md:pt-20">
        <div className="relative z-10 animate-[fade-up_.7s_ease-out_both]">
          <p className="eyebrow flex items-center gap-2">
            <Sparkle className="h-2.5 w-2.5 text-powder" /> concept desk <Sparkle className="h-2.5 w-2.5 text-powder" />
          </p>
          <p className="mt-5 font-display text-2xl italic text-clay sm:text-[1.7rem]">A little desk for big ideas.</p>
          <h1 className="mt-2 text-[3.4rem] leading-[0.95] sm:text-7xl lg:text-[5.6rem]">
            Before the idea <br className="hidden sm:block" />
            becomes a <em className="font-medium text-clay">thing.</em>
          </h1>
          <p className="mt-7 max-w-xl text-lg leading-relaxed text-bark">
            Explore what's already out there. Discover existing solutions, investigate research and find the opportunity
            hiding inside your idea, with every finding traced back to a real source.
          </p>
          <div className="mt-9 flex flex-wrap items-center gap-3">
            <Link to="/new" className="btn-primary px-6 py-3 text-[0.95rem]">
              Explore an idea <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
            <a href="#how" className="btn-secondary px-6 py-3 text-[0.95rem]">
              See how it works
            </a>
          </div>
          <p className="hand mt-8 -rotate-1 text-xl">
            ↳ no sign-up. bring a half-formed thought.
          </p>
        </div>
        <div className="relative mx-auto hidden w-full max-w-sm md:block" aria-hidden="true">
          <div className="absolute inset-x-6 bottom-4 top-10 -rotate-2 rounded-[4px] border border-sand bg-cream shadow-[var(--shadow-lift)]" />
          <div className="absolute inset-x-10 bottom-0 top-16 rotate-3 rounded-[4px] border border-sand/80 bg-paper" />
          <FlowerStem animate className="relative mx-auto h-[26rem] w-auto" />
          <span className="hand absolute -left-12 bottom-3 -rotate-6 text-lg">your idea, pressed &amp; studied</span>
          <Sparkle className="absolute left-4 top-8 h-4 w-4 animate-[fade-up_1s_ease-out_1.6s_both] text-powder" />
          <Sparkle className="absolute bottom-24 right-6 h-3 w-3 animate-[fade-up_1s_ease-out_1.9s_both] text-sage" />
        </div>
      </div>
    </section>
  )
}

function TryIt() {
  const [title, setTitle] = useState('')
  const nav = useNavigate()
  const go = (t: string) => nav('/new', { state: { title: t } })
  return (
    <section aria-labelledby="try-h" className="mx-auto max-w-4xl px-5 sm:px-8">
      <form
        onSubmit={(e) => {
          e.preventDefault()
          go(title)
        }}
        className="card relative -mt-4 overflow-hidden p-6 sm:p-8"
      >
        <div className="absolute inset-y-0 left-9 w-px bg-powder/50 sm:left-12" aria-hidden="true" />
        <div className="pl-6 sm:pl-8">
          <h2 id="try-h" className="font-hand text-2xl font-normal text-plum">Dear desk, I've been thinking about…</h2>
          <label htmlFor="try-title" className="sr-only">Your idea in a sentence</label>
          <div className="mt-3 flex flex-col gap-3 sm:flex-row">
            <input
              id="try-title"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              maxLength={120}
              placeholder="an app that turns lecture recordings into flashcards"
              className="field field-ruled flex-1 border-0 border-b bg-transparent px-1 text-lg focus:ring-0"
            />
            <button type="submit" className="btn-rose">
              Start the notebook <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
          <div className="mt-4 flex flex-wrap items-center gap-2 text-sm">
            <span className="text-olive">or try:</span>
            {PROMPTS.map((p) => (
              <button key={p} type="button" onClick={() => go(p)} className="rounded-[2px] border border-sand bg-paper px-2.5 py-1 text-left text-moss transition-colors hover:border-clay hover:text-oxblood">
                {p}
              </button>
            ))}
          </div>
        </div>
      </form>
    </section>
  )
}

const STEPS = [
  { Icon: Lightbulb, title: 'Write it down', body: 'A title and a few sentences are enough. Add the problem, audience and approach if you have them.' },
  { Icon: Search, title: 'We go looking', body: 'Your idea becomes a dozen searches in different words across the web, GitHub, OpenAlex and Semantic Scholar.' },
  { Icon: ShieldCheck, title: 'We check every claim', body: 'Each finding is tied to a retrieved source. Anything we cannot support is labelled, softened or removed.' },
  { Icon: BookMarked, title: 'You get a report', body: 'Competitors, open source, papers, feasibility, gaps and an MVP plan, ready to revisit or export as a PDF.' },
]

function HowItWorks() {
  return (
    <section id="how" aria-labelledby="how-h" className="mx-auto max-w-6xl scroll-mt-20 px-5 pt-28 sm:px-8">
      <div className="max-w-2xl">
        <p className="eyebrow">How it works</p>
        <h2 id="how-h" className="mt-2 text-5xl leading-tight">From a hunch to a well-read idea.</h2>
      </div>
      <ol className="mt-12 grid gap-px overflow-hidden rounded-[4px] border border-sand/70 bg-sand/70 md:grid-cols-4">
        {STEPS.map((s, i) => (
          <li key={s.title} className="bg-cream p-6">
            <div className="flex items-center justify-between">
              <span className="font-display text-4xl italic text-powder">{i + 1}</span>
              <s.Icon className="h-5 w-5 text-olive" aria-hidden="true" />
            </div>
            <h3 className="mt-4 text-2xl">{s.title}</h3>
            <p className="mt-2 text-sm leading-relaxed text-bark">{s.body}</p>
          </li>
        ))}
      </ol>
    </section>
  )
}

const CAPS = [
  { Icon: Compass, title: 'Competitor discovery', body: 'Direct, indirect and alternative products, compared by what they do rather than what they are called.' },
  { Icon: FolderGit2, title: 'Open-source scan', body: 'Related repositories with stars, language and last activity, straight from the GitHub API.' },
  { Icon: Microscope, title: 'Academic research', body: 'Papers from OpenAlex and Semantic Scholar, sorted into “directly related” and “background”.' },
  { Icon: FlaskConical, title: 'Feasibility', body: 'Complexity signals, data and API dependencies, security concerns and a practical stack.' },
  { Icon: Scale, title: 'Transparent scores', body: 'Five scores with their formula, inputs and confidence shown. Never dressed up as probabilities.' },
  { Icon: FileDown, title: 'Keep & export', body: 'Your desk keeps every report. Bookmark ideas, rerun them later, download a branded PDF.' },
]

function Capabilities() {
  return (
    <section aria-labelledby="caps-h" className="relative mx-auto max-w-6xl px-5 pt-28 sm:px-8">
      <Fern className="pointer-events-none absolute -right-6 top-16 hidden h-56 w-auto opacity-40 lg:block" />
      <p className="eyebrow">What's on the desk</p>
      <h2 id="caps-h" className="mt-2 max-w-2xl text-5xl leading-tight">Everything you'd look up, if you had the afternoon.</h2>
      <ul className="mt-12 grid gap-x-10 gap-y-10 sm:grid-cols-2 lg:grid-cols-3">
        {CAPS.map((c) => (
          <li key={c.title} className="border-t border-sand pt-5">
            <c.Icon className="h-5 w-5 text-clay" aria-hidden="true" />
            <h3 className="mt-3 text-2xl">{c.title}</h3>
            <p className="mt-1.5 text-sm leading-relaxed text-bark">{c.body}</p>
          </li>
        ))}
      </ul>
    </section>
  )
}

function ExamplePreview() {
  const r = demoReport
  return (
    <section aria-labelledby="ex-h" className="mx-auto max-w-6xl px-5 pt-28 sm:px-8">
      <div className="grid items-start gap-10 md:grid-cols-[1fr_1.35fr]">
        <div>
          <p className="eyebrow">An example report</p>
          <h2 id="ex-h" className="mt-2 text-5xl leading-tight">Sixteen sections, every one sourced.</h2>
          <p className="mt-4 leading-relaxed text-bark">
            Here's a peek at a report for <em>{r.idea.title}</em>, a made-up houseplant idea. It is built from fictional
            sources so you can see the format without mistaking it for real research.
          </p>
          <Link to="/example" className="btn-secondary mt-7">Open the example report <ArrowRight className="h-4 w-4" aria-hidden="true" /></Link>
        </div>
        <div className="relative">
          <div className="absolute -right-2 -top-3 z-10 rotate-6 rounded-[2px] border-2 border-plum px-2.5 py-1 font-sans text-xs font-bold uppercase tracking-[0.2em] text-plum">
            Demo data
          </div>
          <div className="card rotate-[0.6deg] p-6 sm:p-8">
            <p className="eyebrow">Research report</p>
            <p className="mt-1 font-display text-4xl font-semibold text-oxblood">{r.idea.title}</p>
            <VineDivider className="my-5" />
            <ul className="space-y-3">
              {r.executive_summary.slice(0, 3).map((c, i) => (
                <li key={i} className="flex gap-3 text-sm">
                  <LabelBadge label={c.label} className="mt-0.5" />
                  <span className="text-bark">
                    {c.text}{' '}
                    {c.source_ids.map((s) => <span key={s} className="mx-0.5 rounded-[2px] bg-powder/25 px-1 font-mono text-[0.68rem] text-oxblood">{s}</span>)}
                  </span>
                </li>
              ))}
            </ul>
            <div className="mt-6 grid grid-cols-3 gap-3 border-t border-sand/60 pt-5">
              {r.scores.slice(0, 3).map((s) => (
                <div key={s.key}>
                  <p className="text-[0.7rem] uppercase tracking-wider text-olive">{s.name.split(' ')[0]}</p>
                  <p className="font-display text-3xl font-semibold text-oxblood">{s.value ?? '–'}<span className="font-sans text-xs font-normal text-olive">/100</span></p>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}

const PRINCIPLES = [
  ['Sources first', 'We retrieve real results before writing a word. The language model can only cite what we found.'],
  ['Every claim labelled', 'Verified, inferred, unverified or not found. You always know how much weight a sentence can bear.'],
  ['Failures disclosed', 'If a search service is down or not configured, the report says so. We never fill the gap with guesses.'],
  ['Never “original”', "We'll say no close matches were found among the sources searched. We won't say it's never been built."],
]

function Evidence() {
  return (
    <section id="evidence" aria-labelledby="ev-h" className="scroll-mt-20 pt-28">
      <div className="border-y border-sand/70 bg-paper/70">
        <div className="mx-auto grid max-w-6xl gap-12 px-5 py-20 sm:px-8 md:grid-cols-2">
          <div>
            <p className="eyebrow">Our evidence philosophy</p>
            <h2 id="ev-h" className="mt-2 text-5xl leading-tight">
              Ideas deserve more than assumptions. <em className="font-medium text-clay">They deserve investigation.</em>
            </h2>
            <p className="mt-5 leading-relaxed text-bark">
              A convincing report that's quietly made up is worse than an honest, incomplete one. So Concept Desk keeps an
              evidence registry for every analysis and checks each claim against it before you see it.
            </p>
            <div className="mt-8"><LabelLegend /></div>
          </div>
          <ul className="grid content-start gap-5 sm:grid-cols-2">
            {PRINCIPLES.map(([t, b]) => (
              <li key={t} className="card p-5">
                <Sprig className="h-7 w-6" />
                <h3 className="mt-2 text-xl">{t}</h3>
                <p className="mt-1 text-sm leading-relaxed text-bark">{b}</p>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  )
}

function FinalCta() {
  return (
    <section aria-labelledby="cta-h" className="mx-auto max-w-3xl px-5 pt-28 text-center sm:px-8">
      <Sprig className="mx-auto h-14 w-12" />
      <h2 id="cta-h" className="mt-4 text-5xl leading-tight sm:text-6xl">Pull up a chair.</h2>
      <p className="mx-auto mt-4 max-w-lg text-lg text-bark">Bring the idea you keep coming back to. We'll find out what's already out there.</p>
      <Link to="/new" className="btn-primary mt-8 px-7 py-3 text-base">Explore an idea <ArrowRight className="h-4 w-4" aria-hidden="true" /></Link>
    </section>
  )
}
