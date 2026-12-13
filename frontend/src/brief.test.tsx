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
  it('opens on the Quick Brief, with no scores and every line marked by how sure it is', () => {
    render(<MemoryRouter><ReportView report={withBrief} /></MemoryRouter>)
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
})
