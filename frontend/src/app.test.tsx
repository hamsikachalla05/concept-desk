import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { LabelBadge } from './components/Evidence'
import { ReportView } from './components/ReportView'
import demo from './data/demo-report.json'
import type { Report } from './lib/types'
import NewIdea, { validate } from './pages/NewIdea'

const report = demo as unknown as Report
const base = { title: '', description: '', problem: '', audience: '', solution: '', category: 'software' as const, tech_preferences: '' }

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
  it('labels demo data and renders all sixteen sections', () => {
    render(<MemoryRouter><ReportView report={report} /></MemoryRouter>)
    expect(screen.getByRole('note')).toHaveTextContent('DEMO DATA')
    for (const h of ['Executive summary', 'Existing products and competitors', 'Relevant academic research', 'Final assessment', 'Search coverage and limitations']) {
      expect(screen.getByRole('heading', { name: new RegExp(h) })).toBeInTheDocument()
    }
    expect(screen.getAllByRole('heading', { level: 2 }).length).toBeGreaterThanOrEqual(19)
  })

  it('shows unscored values honestly instead of a number', () => {
    const r: Report = { ...report, is_demo: false, scores: report.scores.map((s, i) => (i === 0 ? { ...s, value: null, band: 'insufficient' } : s)) }
    render(<MemoryRouter><ReportView report={r} /></MemoryRouter>)
    expect(screen.getAllByText(/not scored/).length).toBeGreaterThan(0)
    expect(screen.queryByRole('note')).toBeNull()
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
