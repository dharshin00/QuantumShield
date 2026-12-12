export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message)
  }
}

async function request(path: string, options: RequestInit = {}) {
  const headers = new Headers(options.headers)
  if (options.method && options.method !== 'GET') headers.set('X-QS-Request', '1')
  const response = await fetch('/api' + path, { ...options, headers, credentials: 'same-origin' })
  if (!response.ok) {
    if (response.status === 401 && !['/me', '/login', '/me/password'].includes(path)) {
      window.dispatchEvent(new Event('qs-session-expired'))
    }
    const body = await response.json().catch(() => null)
    throw new ApiError(typeof body?.detail === 'string' ? body.detail : 'The request failed.', response.status)
  }
  return response
}

export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await request(path, options)
  return response.status === 204 ? undefined as T : response.json()
}

export function post<T>(path: string, data?: unknown) {
  return api<T>(path, { method: 'POST', headers: data === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: data === undefined ? undefined : JSON.stringify(data) })
}

export async function download(id: string, name: string) {
  const response = await request('/files/' + id + '/download')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = name
  anchor.click()
  setTimeout(() => URL.revokeObjectURL(url), 30_000)
}

export interface Profile {
  id: string
  handle: string
  role: 'member' | 'admin'
  key_version: number
  used_bytes: number
  quota: number
}
export interface Overview extends Profile { files: number; active_shares: number }
export interface VaultFile { id: string; name: string; size: number; created: number; media_type: string; suite: string }
export interface Share extends VaultFile {
  grant_id: string
  recipient: string
  outgoing: boolean
  expires: number
  revoked: number | null
  active: boolean
}
export interface KeyCard { handle: string; version: number; fingerprint: string; suite: string }
export interface AuditEvent {
  id: number
  at: number
  event: string
  actor: string | null
  actor_handle: string | null
  subject: string | null
  subject_handle: string | null
  resource: string | null
}
export interface Benchmark {
  runs: number
  message_bytes: number
  tamper_rejected: boolean
  sizes: Record<string, Record<string, number>>
  measurements: { algorithm: string; operation: string; min_us: number; median_us: number; max_us: number }[]
}
