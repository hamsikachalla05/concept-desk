import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ReportView } from './components/ReportView'
import brief from './data/demo-brief.json'
import demo from './data/demo-report.json'
import type { Brief, Report } from './lib/types'

const withBrief = { ...(demo as unknown as Report), brief: brief as Brief }

afterEach(() => vi.restoreAllMocks())

describe('Quick Brief and Deep Research', () => {
  it('opens on the Quick Brief at the top of the page, with Deep Research one tab away', () => {
    const scroll = vi.fn()
    vi.stubGlobal('scrollTo', scroll)
    render(<MemoryRouter><ReportView report={withBrief} /></MemoryRouter>)
    expect(screen.getByRole('tab', { name: 'Quick Brief' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByLabelText('Quick Brief')).toBeInTheDocument()
    expect(screen.queryByRole('navigation', { name: 'Table of contents' })).toBeNull()
    expect(scroll).toHaveBeenCalledWith(expect.objectContaining({ top: 0 }))
    scroll.mockClear()
    fireEvent.click(screen.getByRole('tab', { name: 'Deep Research' }))
    expect(screen.getByRole('navigation', { name: 'Table of contents' })).toBeInTheDocument()
    expect(scroll).toHaveBeenCalledWith(expect.objectContaining({ top: 0 }))
    scroll.mockClear()
    fireEvent.click(screen.getByRole('tab', { name: 'Quick Brief' }))
    expect(scroll).toHaveBeenCalledWith(expect.objectContaining({ top: 0 }))
    vi.unstubAllGlobals()
  })

  it('shows the Quick Brief with no scores and every line marked by how sure it is', () => {
    render(<MemoryRouter><ReportView report={withBrief} /></MemoryRouter>)
    fireEvent.click(screen.getByRole('tab', { name: 'Quick Brief' }))
    expect(screen.getByRole('tab', { name: 'Quick Brief' })).toHaveAttribute('aria-selected', 'true')
    const view = screen.getByLabelText('Quick Brief')
    for (const h of ['Key finding', 'Does something similar exist?', 'Closest existing work', 'Strongest potential differentiation',
      'Is it feasible?', 'Biggest unresolved challenge', 'What to do next', 'Research coverage']) {
      expect(within(view).getByRole('heading', { name: h })).toBeInTheDocument()
    }
    expect(within(view).getAllByRole('listitem').length).toBeGreaterThanOrEqual(3)
    expect(view.textContent).not.toMatch(/\/100|\d+%|probability|score:/i)
    expect(within(view).getAllByText('Missing evidence').length).toBeGreaterThan(0)
    // The deep sections are not on the page until asked for.
    expect(screen.queryByRole('navigation', { name: 'Table of contents' })).toBeNull()
  })

  it('switches to Deep Research and back without fetching anything', () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch')
    render(<MemoryRouter><ReportView report={withBrief} /></MemoryRouter>)
    fireEvent.click(screen.getByRole('tab', { name: 'Quick Brief' }))
    expect(screen.getByLabelText('Quick Brief')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('tab', { name: 'Deep Research' }))
    expect(screen.getByRole('navigation', { name: 'Table of contents' }).querySelectorAll('a')).toHaveLength(7)
    expect(screen.getAllByRole('heading', { level: 2 })).toHaveLength(7)
    fireEvent.click(screen.getByRole('tab', { name: 'Quick Brief' }))
    expect(screen.getByLabelText('Quick Brief')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Read the Deep Research/ }))
    expect(screen.getByRole('tab', { name: 'Deep Research' })).toHaveAttribute('aria-selected', 'true')
    expect(fetchSpy).not.toHaveBeenCalled()
  })

  it('opens an older report without a brief straight in the full view, with no switch', () => {
    render(<MemoryRouter><ReportView report={demo as unknown as Report} /></MemoryRouter>)
    expect(screen.queryByRole('tablist')).toBeNull()
    expect(screen.getByRole('navigation', { name: 'Table of contents' })).toBeInTheDocument()
  })

  it('in Deep Research, shows what already exists before how the idea compares, with no standalone assessment', () => {
    render(<MemoryRouter><ReportView report={withBrief} view="deep" /></MemoryRouter>)
    const heads = screen.getAllByRole('heading').map((h) => h.textContent ?? '')
    const q = Object.fromEntries((withBrief.sections ?? []).map((s) => [s.key, s.title]))
    const order = ['Key findings', 'Idea and problem overview', 'Competitive landscape', 'Existing products', 'Feature comparison',
      'Open-source alternatives', 'Relevant academic research', q.existing_work, 'Originality, differentiation', q.originality, q.differentiation,
      'Technical and practical feasibility', q.feasibility, 'Recommended action plan', 'Research library and sources']
    const at = order.map((t) => heads.findIndex((h) => h.includes(t)))
    expect(at).not.toContain(-1)
    expect(at).toEqual([...at].sort((a, b) => a - b))
    expect(screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent)).not.toContain('Assessment')
  })

  it('loses no citation or assessment item in Deep Research', () => {
    const { container } = render(<MemoryRouter><ReportView report={withBrief} view="deep" /></MemoryRouter>)
    const text = (container.textContent ?? '').replace(/\s+/g, ' ')
    for (const s of withBrief.sections ?? []) {
      for (const item of [...s.limitations, ...s.recommendations]) expect(text).toContain(item.replace(/\s+/g, ' ').replace(/\s*\(?\bS\d+\b\)?/g, '').slice(0, 30))
      for (const e of s.evidence) expect(text).toContain(`[${e.source_id}]`)
    }
    for (const src of withBrief.sources) expect(container.querySelector(`#src-${src.id}`)).not.toBeNull()
  })
})
