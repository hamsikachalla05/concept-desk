// @vitest-environment node
import { afterEach, expect, test, vi } from 'vitest'
import middleware from './middleware.js'

afterEach(() => vi.unstubAllEnvs())

test('private beta protects pages, assets, API rewrites and deep links', async () => {
  const pass = crypto.randomUUID()
  const request = (path, password) => new Request('https://example.org' + path, {
    headers: password ? { authorization: 'Basic ' + btoa('beta:' + password) } : {},
  })
  vi.stubEnv('BETA_PASSWORD', '')
  expect((await middleware(request('/'))).status).toBe(503)
  vi.stubEnv('BETA_PASSWORD', pass)
  for (const path of ['/', '/index.html', '/assets/main.js', '/desk', '/api/health', '/api/analyses']) {
    const denied = await middleware(request(path))
    expect(denied.status).toBe(401)
    expect(denied.headers.get('www-authenticate')).toContain('Basic')
    expect((await middleware(request(path, 'wrong'))).status).toBe(401)
    const allowed = await middleware(request(path, pass))
    expect(allowed.headers.get('x-middleware-next')).toBe('1')
  }
})
