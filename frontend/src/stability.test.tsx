import { act, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter, Route, Routes, useNavigate } from 'react-router-dom'

/** A response whose body never finishes arriving (what the local proxy did to large responses). */
function stalled(signal?: AbortSignal | null) {
  const body = new ReadableStream({
    start(c) {
      c.enqueue(new TextEncoder().encode('{"id":'))
      signal?.addEventListener('abort', () => c.error(new DOMException('Aborted', 'AbortError')))
    },
  })
  return new Response(body, { status: 200, headers: { 'Content-Type': 'application/json' } })
}

const SESSION = () => new Response(JSON.stringify({ migrated: 0, retention_days: 180 }), { status: 200 })

describe('requests never hang the page', () => {
  beforeEach(() => vi.resetModules())
  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('gives up on a response that stops half-way, retries a read once, then reports it', async () => {
    vi.useFakeTimers()
    let reads = 0
    vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit = {}) => {
      if (url.endsWith('/api/session')) return SESSION()
      reads++
      return stalled(init.signal)
    }))
    const { api, ApiError, TIMEOUTS } = await import('./lib/api')
    const p = api.get('abc').catch((e) => e)
    await vi.advanceTimersByTimeAsync(TIMEOUTS.read * 2 + 2000)
    const err = await p
    expect(err).toBeInstanceOf(ApiError)
    expect(err.status).toBe(0)
    expect(err.message).toMatch(/too long/)
    expect(reads).toBe(2)
  })

  it('does not retry a write, and explains a busy server', async () => {
    let posts = 0
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      if (url.endsWith('/api/session')) return SESSION()
      posts++
      return new Response('{}', { status: 503, headers: { 'Retry-After': '30' } })
    }))
    const { api } = await import('./lib/api')
    const err = await api.create({ title: 't', description: 'd' } as never).catch((e) => e)
    expect(posts).toBe(1)
    expect(err.status).toBe(503)
    expect(err.retryAfter).toBe(30)
    expect(err.message).toMatch(/busy right now/)
  })

  it('a report page left mid-request stops polling, and a late answer never replaces the next report', async () => {
    const pending: Record<string, (r: Response) => void> = {}
    const asked: string[] = []
    vi.stubGlobal('fetch', vi.fn((url: string, init: RequestInit = {}) => {
      if (url.endsWith('/api/session')) return Promise.resolve(SESSION())
      const id = url.split('/').pop()!
      asked.push(id)
      return new Promise<Response>((resolve, reject) => {
        pending[id] = resolve
        init.signal?.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')))
      })
    }))
    const { default: Analysis } = await import('./pages/Analysis')
    let go: (to: string) => void = () => {}
    function Nav() {
      go = useNavigate()
      return null
    }
    render(
      <MemoryRouter initialEntries={['/analysis/A']}>
        <Nav />
        <Routes><Route path="/analysis/:id" element={<Analysis />} /></Routes>
      </MemoryRouter>,
    )
    await act(async () => { await Promise.resolve() })
    await act(async () => { go('/analysis/B') })
    const running = (id: string, title: string) => new Response(JSON.stringify({
      id, idea_id: 'i', title, category: 'software', status: 'running', stage: 'search', progress: [], created_at: '', bookmarked: false, report: null,
    }), { status: 200 })
    await act(async () => { pending.B?.(running('B', 'Report B')) })
    await act(async () => { pending.A?.(running('A', 'Report A')) }) // A's answer arrives late
    expect(await screen.findByText('Report B')).toBeTruthy()
    expect(screen.queryByText('Report A')).toBeNull()
  })
})
