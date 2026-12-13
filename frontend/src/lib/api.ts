import type { AnalysisOut, AnalysisSummary, Health, IdeaIn, PdfDraftResult, PdfUpload, UploadInfo } from './types'

const BASE = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '') ?? ''
const HISTORY_KEY = 'concept-desk:search-history'
/** Where older versions of the site kept a browser-made desk id. Read once, then removed. */
const LEGACY_DESK_KEY = 'concept-desk:desk-id'

export type SessionInfo = { migrated: number; retention_days: number }

let session: Promise<SessionInfo | null> | null = null

/**
 * Start (or keep alive) this browser's anonymous session. The server keeps the session in an
 * HttpOnly cookie that page scripts cannot read; nothing identifying is stored here. A desk id
 * left by an older version of the site is offered to the server once (it is only accepted in
 * development) and then removed.
 */
export function ensureSession(): Promise<SessionInfo | null> {
  if (!session) {
    session = (async () => {
      let legacy: string | null = null
      try {
        legacy = localStorage.getItem(LEGACY_DESK_KEY)
      } catch {
        /* storage blocked */
      }
      try {
        const out = await fetchWithin(`${BASE}/api/session`, {
          method: 'POST',
          timeout: TIMEOUTS.write,
          headers: legacy ? { 'X-Desk-Id': legacy } : {},
        }, async (res) => (res.ok ? ((await res.json()) as SessionInfo) : null))
        if (legacy) {
          try {
            localStorage.removeItem(LEGACY_DESK_KEY)
          } catch {
            /* storage blocked */
          }
        }
        return out
      } catch {
        session = null // the server was not reachable: try again with the next request
        return null
      }
    })()
  }
  return session
}

export class ApiError extends Error {
  status: number
  /** Seconds the server asked us to wait (429/503 with Retry-After). */
  retryAfter: number | null
  constructor(status: number, message: string, retryAfter: number | null = null) {
    super(message)
    this.status = status
    this.retryAfter = retryAfter
  }
}

/** True when the request was cancelled by the page itself (navigation, a newer request). Not an error to show. */
export const isAbort = (e: unknown) => e instanceof DOMException && e.name === 'AbortError'

/** How long to wait for an answer before giving up. A stalled request must never leave a spinner forever. */
export const TIMEOUTS = { read: 15_000, write: 30_000, long: 120_000 }

type Opts = RequestInit & { timeout?: number; retries?: number }

const BUSY_MESSAGE = 'Concept Desk is busy right now. Please try again in a minute. Your existing reports are still available.'

/**
 * fetch with a time limit that also covers reading the body (a response can stall half-way), linked to the
 * caller's own signal. `read` turns the response into the result inside that time limit. Throws ApiError(0)
 * on time-out or no connection, and an AbortError when the caller cancelled.
 */
async function fetchWithin<T>(url: string, init: Opts, read: (res: Response) => Promise<T>): Promise<T> {
  const { timeout = TIMEOUTS.read, retries = 0, signal, ...rest } = init
  for (let attempt = 0; ; attempt++) {
    const ctl = new AbortController()
    let timedOut = false
    const timer = setTimeout(() => { timedOut = true; ctl.abort() }, timeout)
    const relay = () => ctl.abort()
    signal?.addEventListener('abort', relay)
    try {
      if (signal?.aborted) throw new DOMException('Aborted', 'AbortError')
      const res = await fetch(url, { ...rest, signal: ctl.signal, credentials: 'include' })
      return await read(res)
    } catch (e) {
      if (signal?.aborted) throw new DOMException('Aborted', 'AbortError')
      if (e instanceof ApiError) throw e
      if (attempt < retries) {
        await new Promise((r) => setTimeout(r, 800))
        continue
      }
      throw new ApiError(0, timedOut
        ? 'The server took too long to answer. It may be starting up; please try again.'
        : 'Could not reach the Concept Desk server. Check your connection and try again.')
    } finally {
      clearTimeout(timer)
      signal?.removeEventListener('abort', relay)
    }
  }
}

function retryAfter(res: Response): number | null {
  const v = Number(res.headers.get('Retry-After'))
  return Number.isFinite(v) && v > 0 ? v : null
}

function describe(detail: unknown): string {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail
      .map((d: { loc?: string[]; msg?: string }) => `${(d.loc ?? []).slice(-1)[0] ?? 'field'}: ${d.msg ?? 'invalid'}`)
      .join('; ')
  }
  return 'Something went wrong.'
}

async function req<T>(path: string, init: Opts = {}, needsSession = true): Promise<T> {
  if (needsSession) await ensureSession()
  const method = (init.method ?? 'GET').toUpperCase()
  return fetchWithin(`${BASE}${path}`, {
    retries: method === 'GET' ? 1 : 0, // reading twice is harmless; writing twice is not
    timeout: method === 'GET' ? TIMEOUTS.read : TIMEOUTS.write,
    ...init,
    headers: { 'Content-Type': 'application/json', ...(init.headers ?? {}) },
  }, async (res) => {
    if (!res.ok) {
      let msg = `Request failed (${res.status})`
      try {
        const detail = (await res.json()).detail
        if (detail !== undefined) msg = describe(detail)
      } catch {
        /* not JSON */
      }
      if ((res.status === 503 || res.status === 429) && msg.startsWith('Request failed')) msg = BUSY_MESSAGE
      throw new ApiError(res.status, msg, retryAfter(res))
    }
    if (res.status === 204) return undefined as T
    return (await res.json()) as T
  })
}

export const api = {
  health: () => req<Health>('/api/health', {}, false),
  create: (idea: IdeaIn) => req<AnalysisOut>('/api/analyses', { method: 'POST', body: JSON.stringify(idea) }),
  list: (params: { q?: string; bookmarked?: boolean } = {}, signal?: AbortSignal) => {
    const qs = new URLSearchParams()
    if (params.q) qs.set('q', params.q)
    if (params.bookmarked !== undefined) qs.set('bookmarked', String(params.bookmarked))
    return req<AnalysisSummary[]>(`/api/analyses${qs.size ? `?${qs}` : ''}`, { signal })
  },
  get: (id: string, signal?: AbortSignal) => req<AnalysisOut>(`/api/analyses/${id}`, { signal }),
  rerun: (id: string) => req<AnalysisOut>(`/api/analyses/${id}/rerun`, { method: 'POST' }),
  remove: (id: string) => req<void>(`/api/analyses/${id}`, { method: 'DELETE' }),
  /** Delete every idea and report of this browser and end its session. */
  async removeEverything() {
    const out = await req<{ ideas: number; analyses: number }>('/api/desk', { method: 'DELETE' })
    session = null // the server ended the session; the next request starts a new one
    return out
  },
  uploadInfo: () => req<UploadInfo>('/api/uploads/info', {}, false),
  /** Send a PDF to be read on the server. The file is the request body; nothing is sent anywhere else. */
  uploadPdf: (file: File) =>
    req<PdfUpload>('/api/uploads/pdf', {
      method: 'POST',
      body: file,
      headers: { 'Content-Type': 'application/pdf', 'X-Filename': encodeURIComponent(file.name) },
      timeout: TIMEOUTS.long,
    }),
  /** Only after the person agreed: sends the extracted text and the chosen pictures to an AI model. */
  draftPdf: (body: {
    ticket: string; consent: boolean; consent_version: string; pages: { page: number; text: string }[]
    visuals: { id: string; page: number; kind: string; ocr_text: string; preview: string | null }[]; include_visuals: string[]
  }) => req<PdfDraftResult>('/api/uploads/draft', { method: 'POST', body: JSON.stringify(body), timeout: TIMEOUTS.long }),
  bookmark: (ideaId: string, bookmarked: boolean) =>
    req<AnalysisSummary | null>(`/api/ideas/${ideaId}/bookmark`, { method: 'PATCH', body: JSON.stringify({ bookmarked }) }),
  /** Download a report's PDF, the Quick Brief or the full Deep Research. Made on the server from the saved report: no AI is involved. */
  async downloadPdf(id: string | 'demo', filename: string, view: 'brief' | 'deep' = 'deep', signal?: AbortSignal) {
    const path = (id === 'demo' ? '/api/demo/report/pdf' : `/api/analyses/${id}/pdf`) + `?view=${view}`
    if (id !== 'demo') await ensureSession()
    const blob = await fetchWithin(`${BASE}${path}`, { timeout: 60_000, retries: 1, signal }, async (res) => {
      if (!res.ok) {
        const busy = res.status === 503 || res.status === 429
        throw new ApiError(res.status, busy ? 'Many PDFs are being prepared right now. Please try again in a moment.' : 'The PDF could not be made. Please try again.', retryAfter(res))
      }
      return res.blob()
    })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = filename
    a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 1000)
  },
}

export const history = {
  all(): string[] {
    try {
      return JSON.parse(localStorage.getItem(HISTORY_KEY) ?? '[]')
    } catch {
      return []
    }
  },
  add(q: string) {
    const t = q.trim()
    if (!t) return
    const next = [t, ...history.all().filter((x) => x !== t)].slice(0, 8)
    localStorage.setItem(HISTORY_KEY, JSON.stringify(next))
  },
  clear() {
    localStorage.removeItem(HISTORY_KEY)
  },
}
