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
        const res = await fetch(`${BASE}/api/session`, {
          method: 'POST',
          credentials: 'include',
          headers: legacy ? { 'X-Desk-Id': legacy } : {},
        })
        if (legacy) {
          try {
            localStorage.removeItem(LEGACY_DESK_KEY)
          } catch {
            /* storage blocked */
          }
        }
        return res.ok ? ((await res.json()) as SessionInfo) : null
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
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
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

async function req<T>(path: string, init: RequestInit = {}, needsSession = true): Promise<T> {
  if (needsSession) await ensureSession()
  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, {
      ...init,
      credentials: 'include',
      headers: { 'Content-Type': 'application/json', ...(init.headers ?? {}) },
    })
  } catch {
    throw new ApiError(0, 'Could not reach the Concept Desk server. Is the API running?')
  }
  if (!res.ok) {
    let msg = `Request failed (${res.status})`
    try {
      msg = describe((await res.json()).detail)
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, msg)
  }
  if (res.status === 204) return undefined as T
  return res.json() as Promise<T>
}

export const api = {
  health: () => req<Health>('/api/health', {}, false),
  create: (idea: IdeaIn) => req<AnalysisOut>('/api/analyses', { method: 'POST', body: JSON.stringify(idea) }),
  list: (params: { q?: string; bookmarked?: boolean } = {}) => {
    const qs = new URLSearchParams()
    if (params.q) qs.set('q', params.q)
    if (params.bookmarked !== undefined) qs.set('bookmarked', String(params.bookmarked))
    return req<AnalysisSummary[]>(`/api/analyses${qs.size ? `?${qs}` : ''}`)
  },
  get: (id: string) => req<AnalysisOut>(`/api/analyses/${id}`),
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
    }),
  /** Only after the person agreed: sends the extracted text and the chosen pictures to an AI model. */
  draftPdf: (body: {
    ticket: string; consent: boolean; consent_version: string; pages: { page: number; text: string }[]
    visuals: { id: string; page: number; kind: string; ocr_text: string; preview: string | null }[]; include_visuals: string[]
  }) => req<PdfDraftResult>('/api/uploads/draft', { method: 'POST', body: JSON.stringify(body) }),
  bookmark: (ideaId: string, bookmarked: boolean) =>
    req<AnalysisSummary | null>(`/api/ideas/${ideaId}/bookmark`, { method: 'PATCH', body: JSON.stringify({ bookmarked }) }),
  async downloadPdf(id: string | 'demo', filename: string) {
    const path = id === 'demo' ? '/api/demo/report/pdf' : `/api/analyses/${id}/pdf`
    if (id !== 'demo') await ensureSession()
    const res = await fetch(`${BASE}${path}`, { credentials: 'include' }).catch(() => null)
    if (!res || !res.ok) throw new ApiError(res?.status ?? 0, 'The PDF could not be generated. Is the API running?')
    const blob = await res.blob()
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
