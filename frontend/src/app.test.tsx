import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { LabelBadge } from './components/Evidence'
import { ReportView } from './components/ReportView'
import demo from './data/demo-report.json'
import oldDemo from './fixtures/old-v2-report.json'
import type { Report } from './lib/types'
import NewIdea, { validate } from './pages/NewIdea'
import Landing from './pages/Landing'
import { fireEvent } from '@testing-library/react'

const report = demo as unknown as Report
/** The demo as it was made with the earlier score-based (v2) method, for the historical-scores views. */
const scored = oldDemo as unknown as Report
const base = { title: '', description: '', problem: '', audience: '', solution: '', category: 'software' as const, tech_preferences: '', pdf_notes: '' }

describe('idea validation', () => {
  it('needs only a title and description', () => {
    expect(validate(base)).toHaveProperty('title')
    expect(validate(base)).toHaveProperty('description')
    expect(validate({ ...base, title: 'Petal Clinic', description: 'A plant diagnosis app for new owners.' })).toEqual({})
  })
  it('enforces maximum lengths', () => {
    const e = validate({ ...base, title: 'ok title', description: 'x'.repeat(30), audience: 'a'.repeat(501) })
    expect(e.audience).toMatch(/500/)
  })
})

describe('report view', () => {
  it('labels demo data and renders every section, the written assessment included', () => {
    render(<MemoryRouter><ReportView report={report} /></MemoryRouter>)
    expect(screen.getByRole('note')).toHaveTextContent('DEMO DATA')
    for (const h of ['Key findings', 'Existing products', 'Relevant academic research', 'Search coverage and limitations', 'Research library and sources']) {
      expect(screen.getByRole('heading', { name: new RegExp(h) })).toBeInTheDocument()
    }
    // Seven sections, each with its parts; the final assessment is kept, folded under the key findings.
    expect(screen.getAllByRole('heading', { level: 2 })).toHaveLength(7)
    expect(screen.getByText(/Final assessment/)).toBeInTheDocument()
  })

  it('shows withheld V2 scores honestly instead of a number', () => {
    const r: Report = { ...scored, is_demo: false, scores: scored.scores.map((s, i) => (i === 0 ? { ...s, value: null, band: 'insufficient', state: 'withheld' } : s)) }
    render(<MemoryRouter><ReportView report={r} /></MemoryRouter>)
    expect(screen.getAllByText(/withheld/i).length).toBeGreaterThan(0)
    expect(screen.queryByRole('note')).toBeNull()
  })

  it('shows V2 criteria with weights and ratings, and no overall score', () => {
    render(<MemoryRouter><ReportView report={scored} /></MemoryRouter>)
    expect(scored.scores.map((s) => s.key)).toEqual(['novelty', 'similarity', 'differentiation', 'feasibility', 'potential'])
    expect(screen.getAllByText(/Core contribution/).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/there is no overall score/).length).toBeGreaterThan(0)
  })

  it('still shows old (v1) scores the old way', () => {
    const r: Report = { ...scored, is_demo: false, methodology: '2026-12-12.2',
      scores: scored.scores.map((s, i) => ({ ...s, engine: 'v1' as const, state: null, criteria_detail: [], ...(i === 0 ? { value: null, band: 'insufficient' as const } : {}) })) }
    render(<MemoryRouter><ReportView report={r} /></MemoryRouter>)
    expect(screen.getAllByText(/not scored/).length).toBeGreaterThan(0)
  })

  it('renders evidence labels with readable text', () => {
    render(<LabelBadge label="NOT_FOUND" />)
    expect(screen.getByText('Not found')).toBeInTheDocument()
  })
})

describe('privacy notice', () => {
  it('tells people what happens to an idea before they submit it', () => {
    render(<MemoryRouter><NewIdea /></MemoryRouter>)
    const note = screen.getByRole('note', { name: 'Privacy notice' })
    expect(note).toHaveTextContent(/language-model provider/)
    expect(note).toHaveTextContent(/180 days/)
    expect(note).toHaveTextContent(/confidential/)
  })
})

describe('landing', () => {
  it('shows what the example report found, from the demo data, without museum wording', () => {
    const { container } = render(<MemoryRouter><Landing /></MemoryRouter>)
    const cards = screen.getAllByRole('button', { pressed: false })
    expect(screen.getByRole('button', { pressed: true })).toHaveTextContent(`${report.competitors.length} products found`)
    fireEvent.click(cards.find((c) => c.textContent?.includes('Academic papers'))!)
    expect(screen.getByRole('button', { pressed: true })).toHaveTextContent(`${report.research.length} papers`)
    expect(container.textContent).not.toMatch(/museum|curiosity cabinet|specimen|exhibit|curator/i)
  })
})

describe('report view', () => {
  it('has a contents list linking every section, and citations jump to their source', () => {
    render(<MemoryRouter><ReportView report={report} back={{ to: '/', label: 'Overview' }} /></MemoryRouter>)
    const toc = screen.getByRole('navigation', { name: 'Table of contents' })
    expect(toc.querySelectorAll('a').length).toBe(7)
    expect(screen.getByRole('link', { name: /Overview/ })).toHaveAttribute('href', '/')
    const first = report.executive_summary.find((c) => c.source_ids.length)!
    expect(screen.getAllByRole('link', { name: `[${first.source_ids[0]}]` })[0]).toHaveAttribute('href', `#src-${first.source_ids[0]}`)
  })
})

describe('old reports', () => {
  it('marks a report made with the earlier score-based method as historical, and offers a rerun', () => {
    const old = { ...scored, is_demo: false, methodology: '2026-12-11.3',
      limitations: { ...scored.limitations, notes: ['This report was made with an earlier method. Run it again to update it.', ...scored.limitations.notes] } }
    let reran = 0
    render(<MemoryRouter><ReportView report={old as Report} onRerun={() => { reran++ }} /></MemoryRouter>)
    expect(screen.getByRole('alert', { name: 'Earlier method' })).toHaveTextContent(/2026-12-11\.3/)
    expect(screen.getByRole('alert', { name: 'Earlier method' })).toHaveTextContent(/historical record only, not as a current/)
    expect(screen.getByText('Show the earlier scores')).toBeInTheDocument()  // collapsed, not shown as current
    fireEvent.click(screen.getByRole('button', { name: /Research again with the current method/ }))
    expect(reran).toBe(1)
  })

  it('shows the five written sections and no scores on a current report', () => {
    const current = { ...report, scores: [], sections: SECTIONS_Q }
    render(<MemoryRouter><ReportView report={current as Report} /></MemoryRouter>)
    for (const t of ['Originality', 'Existing work and similarity', 'Differentiation', 'Technical feasibility', 'Commercial potential']) {
      expect(screen.getByRole('heading', { name: t, level: 3 })).toBeInTheDocument()
    }
    expect(screen.getByText('Proposed contribution')).toBeInTheDocument()
    expect(screen.getAllByText('Partial overlap')).toHaveLength(5)
    expect(screen.queryByText(/\/100/)).toBeNull()
    expect(screen.queryByText('Show the earlier scores')).toBeNull()
  })

  it('shows no such banner on a current report', () => {
    render(<MemoryRouter><ReportView report={report} /></MemoryRouter>)
    expect(screen.queryByRole('alert', { name: 'Earlier method' })).toBeNull()
  })
})

const SECTIONS_Q = ['originality', 'existing_work', 'differentiation', 'feasibility', 'potential'].map((key, i) => ({
  key, title: ['Originality', 'Existing work and similarity', 'Differentiation', 'Technical feasibility', 'Commercial potential'][i],
  assessment: `Reasoning about ${key}. More detail.`, proposed: key === 'originality' ? 'A new thing.' : null,
  demonstrated: key === 'originality' ? 'Nothing yet.' : null,
  evidence: [{ source_id: 'S1', role: 'partial overlap', shows: 'what it shows', quote: '', quote_checked: false }],
  limitations: ['Only excerpts were read.'], recommendations: ['Talk to five users.'], written_by: 'model',
}))
