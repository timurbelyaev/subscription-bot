import { getInitData } from './tg'
import type {
  AdminsResponse,
  AuditResponse,
  StatsResponse,
  UserCardResponse,
  UsersResponse,
} from './types'

const DEV_USER_ID = import.meta.env.VITE_DEV_USER_ID ?? ''

function headers(): HeadersInit {
  const h: Record<string, string> = { 'Content-Type': 'application/json' }
  const init = getInitData()
  if (init) h['X-Telegram-Init-Data'] = init
  if (DEV_USER_ID) h['X-Dev-User-Id'] = DEV_USER_ID
  return h
}

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`/api/admin${path}`, { headers: headers() })
  if (!res.ok) throw new Error(`HTTP ${res.status}`)
  return res.json() as Promise<T>
}

async function post<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(`/api/admin${path}`, {
    method: 'POST',
    headers: headers(),
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  if (!res.ok) {
    const err = (await res.json().catch(() => ({}))) as { error?: string }
    throw new Error(err.error ?? `HTTP ${res.status}`)
  }
  return res.json() as Promise<T>
}

async function del<T>(path: string): Promise<T> {
  const res = await fetch(`/api/admin${path}`, { method: 'DELETE', headers: headers() })
  if (!res.ok) {
    const err = (await res.json().catch(() => ({}))) as { error?: string }
    throw new Error(err.error ?? `HTTP ${res.status}`)
  }
  return res.json() as Promise<T>
}

export const fetchStats = () => get<StatsResponse>('/stats')

export const fetchUsers = (q: string, limit: number, offset: number) =>
  get<UsersResponse>(`/users?q=${encodeURIComponent(q)}&limit=${limit}&offset=${offset}`)

export const fetchUserCard = (tgId: number) => get<UserCardResponse>(`/users/${tgId}`)

export const grantAccess = (tgId: number, plan: string) =>
  post<{ ok: boolean; expiry_date: string }>(`/users/${tgId}/grant`, { plan })

export const kickUser = (tgId: number) =>
  post<{ ok: boolean }>(`/users/${tgId}/kick`)

export const fetchAudit = (limit: number, offset: number) =>
  get<AuditResponse>(`/audit?limit=${limit}&offset=${offset}`)

export const fetchAdmins = () => get<AdminsResponse>('/admins')

export const addAdmin = (tgId: number, role: string) =>
  post<{ ok: boolean }>('/admins', { tg_id: tgId, role })

export const removeAdmin = (tgId: number) => del<{ ok: boolean }>(`/admins/${tgId}`)
