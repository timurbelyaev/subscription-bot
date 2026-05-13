import { useEffect, useState } from 'react'
import { fetchUserCard, grantAccess, kickUser } from '../api'
import type { UserCardResponse } from '../types'
import { haptic } from '../tg'

const PLANS = [
  { id: 'monthly', label: '1 месяц' },
  { id: 'quarterly', label: '3 месяца' },
  { id: 'yearly', label: '1 год' },
]

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString('ru-RU', { day: 'numeric', month: 'short', year: 'numeric' })
}

function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString('ru-RU', {
    day: 'numeric', month: 'short', year: 'numeric',
    hour: '2-digit', minute: '2-digit',
  })
}

interface Props {
  tgId: number
  onBack: () => void
}

export default function UserCard({ tgId, onBack }: Props) {
  const [data, setData] = useState<UserCardResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [grantPlan, setGrantPlan] = useState('monthly')
  const [granting, setGranting] = useState(false)
  const [kicking, setKicking] = useState(false)
  const [actionError, setActionError] = useState('')
  const [actionOk, setActionOk] = useState('')

  useEffect(() => {
    fetchUserCard(tgId)
      .then(d => { setData(d); setLoading(false) })
      .catch(() => setLoading(false))
  }, [tgId])

  const handleGrant = async () => {
    if (granting) return
    haptic()
    setGranting(true)
    setActionError('')
    setActionOk('')
    try {
      const r = await grantAccess(tgId, grantPlan)
      setActionOk(`Доступ выдан до ${formatDate(r.expiry_date)}`)
      haptic('success')
      const updated = await fetchUserCard(tgId)
      setData(updated)
    } catch (e) {
      setActionError(e instanceof Error ? e.message : 'Ошибка')
      haptic('error')
    } finally {
      setGranting(false)
    }
  }

  const handleKick = async () => {
    if (kicking) return
    if (!confirm('Кикнуть пользователя?')) return
    haptic()
    setKicking(true)
    setActionError('')
    setActionOk('')
    try {
      await kickUser(tgId)
      setActionOk('Пользователь кикнут')
      haptic('success')
      const updated = await fetchUserCard(tgId)
      setData(updated)
    } catch (e) {
      setActionError(e instanceof Error ? e.message : 'Ошибка')
      haptic('error')
    } finally {
      setKicking(false)
    }
  }

  if (loading) {
    return (
      <div className="screen screen--center">
        <div className="spinner" />
      </div>
    )
  }

  if (!data) {
    return (
      <div className="screen screen--center">
        <p className="muted">Пользователь не найден</p>
        <button className="btn btn--secondary btn--sm" style={{ marginTop: 16 }} onClick={onBack}>Назад</button>
      </div>
    )
  }

  const { user, subscriptions, transactions } = data
  const activeSub = subscriptions.find(s => s.status === 'active' || s.status === 'grace')

  const displayName = user.first_name
    ? `${user.first_name}${user.last_name ? ' ' + user.last_name : ''}`
    : `#${user.tg_id}`

  return (
    <div className="screen" style={{ paddingBottom: 24 }}>
      {/* Header */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
        <div style={{
          width: 48, height: 48, borderRadius: '50%',
          background: 'var(--accent-soft)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          fontSize: 20, flexShrink: 0,
        }}>
          {displayName.slice(0, 1).toUpperCase()}
        </div>
        <div>
          <p className="page-title" style={{ fontSize: 17 }}>{displayName}</p>
          {user.username && <p className="muted" style={{ fontSize: 13 }}>@{user.username}</p>}
        </div>
      </div>

      {/* User info */}
      <div className="card">
        <div className="info-row">
          <span className="info-key">Telegram ID</span>
          <span className="info-val">{user.tg_id}</span>
        </div>
        {user.email && (
          <div className="info-row">
            <span className="info-key">Email</span>
            <span className="info-val">{user.email}</span>
          </div>
        )}
        <div className="info-row">
          <span className="info-key">Зарегистрирован</span>
          <span className="info-val">{formatDate(user.created_at)}</span>
        </div>
      </div>

      {/* Active subscription */}
      {activeSub && (
        <div className="card">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
            <p style={{ fontWeight: 600, fontSize: 14 }}>Активная подписка</p>
            <span className={`badge badge--${activeSub.status}`}>{activeSub.status}</span>
          </div>
          <div className="info-row">
            <span className="info-key">Тариф</span>
            <span className="info-val">{activeSub.plan}</span>
          </div>
          <div className="info-row">
            <span className="info-key">Истекает</span>
            <span className="info-val">{formatDate(activeSub.expiry_date)}</span>
          </div>
          <div className="info-row">
            <span className="info-key">Автопродление</span>
            <span className="info-val">{activeSub.auto_renew ? '✓ Вкл' : '✗ Выкл'}</span>
          </div>
        </div>
      )}

      {/* Actions */}
      <div className="card">
        <p style={{ fontWeight: 600, fontSize: 14, marginBottom: 12 }}>Действия</p>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap', marginBottom: 10 }}>
          <select className="select" value={grantPlan} onChange={e => setGrantPlan(e.target.value)}>
            {PLANS.map(p => <option key={p.id} value={p.id}>{p.label}</option>)}
          </select>
          <button className="btn btn--primary btn--sm" onClick={handleGrant} disabled={granting}>
            {granting ? '...' : 'Выдать доступ'}
          </button>
        </div>
        {activeSub && (
          <button className="btn btn--danger btn--sm" onClick={handleKick} disabled={kicking}>
            {kicking ? '...' : 'Кикнуть'}
          </button>
        )}
        {actionOk && <p style={{ color: 'var(--success)', fontSize: 13, marginTop: 8 }}>{actionOk}</p>}
        {actionError && <p className="error-text" style={{ marginTop: 8 }}>{actionError}</p>}
      </div>

      {/* Transaction history */}
      {transactions.length > 0 && (
        <>
          <p className="section-label">История транзакций</p>
          <div className="list">
            {transactions.map(tx => (
              <div className="card" key={tx.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <div>
                  <p style={{ fontSize: 13, fontWeight: 500 }}>
                    {tx.kind === 'initial' ? 'Первичная' : tx.kind === 'recurrent' ? 'Рекуррент' : 'Ручная'}
                  </p>
                  <p className="muted" style={{ fontSize: 12, marginTop: 2 }}>{formatDateTime(tx.created_at)}</p>
                </div>
                <div style={{ textAlign: 'right' }}>
                  <p style={{ fontWeight: 600 }}>{tx.amount} ₽</p>
                  <span className={`badge badge--${tx.status === 'success' ? 'active' : 'expired'}`} style={{ fontSize: 10, marginTop: 2 }}>
                    {tx.status}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </>
      )}

      {/* Subscription history */}
      {subscriptions.filter(s => s.status !== 'active' && s.status !== 'grace').length > 0 && (
        <>
          <p className="section-label">История подписок</p>
          <div className="list">
            {subscriptions
              .filter(s => s.status !== 'active' && s.status !== 'grace')
              .map(s => (
                <div className="card" key={s.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div>
                    <p style={{ fontSize: 13, fontWeight: 500 }}>{s.plan}</p>
                    <p className="muted" style={{ fontSize: 12, marginTop: 2 }}>
                      {formatDate(s.started_at)} – {formatDate(s.expiry_date)}
                    </p>
                  </div>
                  <span className={`badge badge--${s.status}`}>{s.status}</span>
                </div>
              ))}
          </div>
        </>
      )}
    </div>
  )
}
