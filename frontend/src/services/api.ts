import type {
  CategoryInfo, DiskInfo, DownloadItem, Game, ScrapeStatus, Settings, Source,
} from '../types'

class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { ...(init.headers as Record<string, string>) }
  if (init.body) headers['Content-Type'] = 'application/json'
  const token = localStorage.getItem('kh_admin_token')
  if (token) headers['X-Admin-Token'] = token
  const res = await fetch(path, { ...init, headers })
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`
    try {
      const body = await res.json()
      if (typeof body.detail === 'string') detail = body.detail
    } catch { /* keep default */ }
    throw new ApiError(res.status, detail)
  }
  if (res.status === 204) return undefined as T
  return res.json() as Promise<T>
}

export const api = {
  // ---- games ----
  games: (params: Record<string, string | number | undefined> = {}) => {
    const q = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== '') q.set(k, String(v))
    })
    return request<{ total: number; page: number; page_size: number; games: Game[] }>(
      `/api/games?${q.toString()}`,
    )
  },
  game: (id: string) => request<Game>(`/api/games/${encodeURIComponent(id)}`),
  search: (q: string) =>
    request<{ query: string; results: Game[] }>(`/api/search?q=${encodeURIComponent(q)}`),
  categories: () => request<CategoryInfo>('/api/categories'),

  // ---- downloads ----
  downloads: () =>
    request<{ downloads: DownloadItem[]; max_concurrent: number; active: number }>(
      '/api/downloads',
    ),
  download: (id: string) => request<DownloadItem>(`/api/downloads/${id}`),
  createDownload: (body: { game_id?: string; url?: string; title?: string; sha256?: string; size_bytes?: number }) =>
    request<DownloadItem & { already_existed: boolean }>('/api/downloads', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  pause: (id: string) => request<DownloadItem>(`/api/downloads/${id}/pause`, { method: 'POST' }),
  resume: (id: string) => request<DownloadItem>(`/api/downloads/${id}/resume`, { method: 'POST' }),
  cancel: (id: string) => request<DownloadItem>(`/api/downloads/${id}/cancel`, { method: 'POST' }),
  retry: (id: string) => request<DownloadItem>(`/api/downloads/${id}/retry`, { method: 'POST' }),
  retryFailed: () => request<{ retried: number }>('/api/downloads/retry-failed', { method: 'POST' }),
  pauseAll: () => request<{ paused: boolean }>('/api/downloads/pause-all', { method: 'POST' }),
  reorder: (ids: string[]) =>
    request<{ downloads: DownloadItem[] }>('/api/downloads/reorder', {
      method: 'POST',
      body: JSON.stringify({ ids }),
    }),
  deleteDownload: (id: string, removeFile: boolean) =>
    request<{ deleted: string }>(`/api/downloads/${id}?remove_file=${removeFile}`, {
      method: 'DELETE',
    }),

  // ---- settings / storage ----
  settings: () => request<Settings>('/api/settings'),
  updateSettings: (patch: Partial<Settings>) =>
    request<Settings>('/api/settings', { method: 'PUT', body: JSON.stringify(patch) }),
  storage: () => request<DiskInfo>('/api/storage'),

  // ---- scraper / sources ----
  scraperStatus: () => request<ScrapeStatus>('/api/scraper/status'),
  scraperStart: (body: {
    source_id: string
    url?: string
    max_pages?: number
    delay_seconds?: number
    concurrency?: number
  }) => request<ScrapeStatus>('/api/scraper/start', { method: 'POST', body: JSON.stringify(body) }),
  scraperCancel: () => request<{ cancelled: boolean }>('/api/scraper/cancel', { method: 'POST' }),
  sources: () => request<{ sources: Source[]; adapters: string[] }>('/api/sources'),
  createSource: (body: {
    name: string
    base_url: string
    allowed_domains: string[]
    license_status?: string
    notes?: string
  }) => request<Source>('/api/sources', { method: 'POST', body: JSON.stringify(body) }),
  updateSource: (id: string, body: Partial<Source>) =>
    request<Source>(`/api/sources/${id}`, { method: 'PUT', body: JSON.stringify(body) }),
  deleteSource: (id: string) => request<{ deleted: string }>(`/api/sources/${id}`, { method: 'DELETE' }),

  // ---- logs ----
  logs: () => request<{ files: { name: string; exists: boolean; size_bytes: number }[]; dir: string }>('/api/logs'),
  logTail: (name: string, lines = 200) =>
    request<{ name: string; lines: Record<string, unknown>[] }>(
      `/api/logs/${name}?lines=${lines}`,
    ),
}

export { ApiError }
