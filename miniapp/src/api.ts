import type { MeResponse, Transaction } from './types'
import { tg } from './tg'

function headers(): Record<string, string> {
  const h: Record<string, string> = { 'Content-Type': 'application/json' }
  const initData = tg?.initData ?? ''
  if (initData) {
    h['X-Telegram-Init-Data'] = initData
  } else if (import.meta.env.DEV) {
    // Dev mode: authenticate as a local user without Telegram WebApp
    const uid = import.meta.env.VITE_DEV_USER_ID
    if (uid) h['X-Dev-User-Id'] = String(uid)
  }
  return h
}

export async function fetchMe(): Promise<MeResponse> {
  const res = await fetch('/api/twa/me', { headers: headers() })
  if (!res.ok) throw new Error('auth_failed')
  return res.json() as Promise<MeResponse>
}

export async function buyPlan(plan: string): Promise<string> {
  const res = await fetch('/api/twa/buy', {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify({ plan }),
  })
  if (!res.ok) throw new Error('buy_failed')
  const data = await res.json() as { payment_url: string }
  return data.payment_url
}

export async function toggleAutoRenew(): Promise<boolean> {
  const res = await fetch('/api/twa/auto_renew', {
    method: 'PATCH',
    headers: headers(),
  })
  if (!res.ok) throw new Error('toggle_failed')
  const data = await res.json() as { auto_renew: boolean }
  return data.auto_renew
}

export async function fetchTransactions(): Promise<Transaction[]> {
  const res = await fetch('/api/twa/transactions', { headers: headers() })
  if (!res.ok) return []
  const data = await res.json() as { transactions: Transaction[] }
  return data.transactions
}
