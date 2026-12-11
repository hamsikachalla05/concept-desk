import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

type Call = { url: string; init: RequestInit }

function mockFetch(calls: Call[]) {
  return vi.fn(async (url: string, init: RequestInit = {}) => {
    calls.push({ url, init })
    const body = url.endsWith('/api/session') ? { migrated: 0, retention_days: 180 } : []
    return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
  })
}

describe('anonymous session', () => {
  let calls: Call[]

  beforeEach(() => {
    vi.resetModules()
    localStorage.clear()
    calls = []
    vi.stubGlobal('fetch', mockFetch(calls))
  })
  afterEach(() => vi.unstubAllGlobals())

  it('starts the session once, sends cookies, and never sends a desk id header', async () => {
    const { api } = await import('./lib/api')
    await Promise.all([api.list(), api.list()])
    expect(calls.filter((c) => c.url.endsWith('/api/session'))).toHaveLength(1)
    expect(calls[0].url).toMatch(/\/api\/session$/) // before any desk request
    for (const c of calls) {
      expect(c.init.credentials).toBe('include')
      expect(JSON.stringify(c.init.headers ?? {})).not.toMatch(/X-Desk-Id/i)
    }
    expect(localStorage.length).toBe(0) // nothing identifying is kept by the page
  })

  it('offers an old desk id once, then removes it', async () => {
    localStorage.setItem('concept-desk:desk-id', '3f2b8c1e-9a4d-4e7b-8c61-5d0a92f7b314')
    const { api } = await import('./lib/api')
    await api.list()
    const first = calls[0]
    expect(first.url).toMatch(/\/api\/session$/)
    expect((first.init.headers as Record<string, string>)['X-Desk-Id']).toBe('3f2b8c1e-9a4d-4e7b-8c61-5d0a92f7b314')
    expect(localStorage.getItem('concept-desk:desk-id')).toBeNull()
  })

  it('health needs no session', async () => {
    const { api } = await import('./lib/api')
    await api.health()
    expect(calls.map((c) => c.url)).toEqual(['/api/health'])
  })

  it('delete everything calls the desk endpoint and starts a fresh session next time', async () => {
    const { api } = await import('./lib/api')
    await api.list()
    await api.removeEverything()
    await api.list()
    expect(calls.map((c) => `${c.init.method ?? 'GET'} ${c.url}`)).toEqual([
      'POST /api/session', 'GET /api/analyses', 'DELETE /api/desk', 'POST /api/session', 'GET /api/analyses',
    ])
  })
})
