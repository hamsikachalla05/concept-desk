import type { AnalysisOut, AnalysisSummary, Health, IdeaIn } from './types'

const BASE = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '') ?? ''
const DESK_KEY = 'concept-desk:desk-id'
const HISTORY_KEY = 'concept-desk:search-history'

/** An anonymous id that scopes analyses to this browser. Not authentication. */
export function deskId(): string {
  let id = localStorage.getItem(DESK_KEY)
  if (!id) {
    id = crypto.randomUUID()
    localStorage.setItem(DESK_KEY, id)
  }
  return id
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

async function req<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, {
      ...init,
      headers: { 'Content-Type': 'application/json', 'X-Desk-Id': deskId(), ...(init.headers ?? {}) },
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
  health: () => req<Health>('/api/health'),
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
  bookmark: (ideaId: string, bookmarked: boolean) =>
    req<AnalysisSummary | null>(`/api/ideas/${ideaId}/bookmark`, { method: 'PATCH', body: JSON.stringify({ bookmarked }) }),
  async downloadPdf(id: string | 'demo', filename: string) {
    const path = id === 'demo' ? '/api/demo/report/pdf' : `/api/analyses/${id}/pdf`
    const res = await fetch(`${BASE}${path}`, { headers: { 'X-Desk-Id': deskId() } }).catch(() => null)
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
