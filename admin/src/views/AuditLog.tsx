import { useEffect, useState } from 'react'
import { fetchAudit } from '../api'
import type { AuditEvent } from '../types'

const PAGE = 50

function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString('ru-RU', {
    day: 'numeric', month: 'short',
    hour: '2-digit', minute: '2-digit',
  })
}

function eventLabel(action: string): string {
  const map: Record<string, string> = {
    payment_received: '💳 Оплата',
    subscription_expired: '⏰ Истекла',
    subscription_grace: '⏳ Grace',
    subscription_renewed: '♻️ Продлена',
    subscription_cancelled: '✗ Отменена',
    user_kicked: '🚫 Кик',
    admin_grant: '✅ Выдача доступа',
    admin_kick: '🔨 Кик (адм.)',
    admin_added: '➕ Новый админ',
    admin_removed: '➖ Удалён админ',
    auto_renew_toggled: '🔄 Автопродление',
  }
  return map[action] ?? action
}

export default function AuditLog() {
  const [events, setEvents] = useState<AuditEvent[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    fetchAudit(PAGE, 0)
      .then(r => { setEvents(r.events); setTotal(r.total); setLoading(false) })
      .catch(() => setLoading(false))
  }, [])

  const loadMore = () => {
    setLoading(true)
    fetchAudit(PAGE, events.length)
      .then(r => { setEvents(prev => [...prev, ...r.events]); setLoading(false) })
      .catch(() => setLoading(false))
  }

  if (loading && events.length === 0) {
    return (
      <div className="screen screen--center">
        <div className="spinner" />
      </div>
    )
  }

  return (
    <div className="screen">
      <p className="page-title">Лента событий</p>
      {total > 0 && <p className="section-label">{total} событий</p>}

      <div className="list">
        {events.map(ev => (
          <div className="event-row" key={ev.id}>
            <p className="event-action">{eventLabel(ev.action)}</p>
            <p className="event-meta">
              {ev.target_user_id && `→ #${ev.target_user_id}`}
              {ev.actor_id && ev.actor_id !== ev.target_user_id && ` (адм. #${ev.actor_id})`}
              {' · '}
              {formatDateTime(ev.created_at)}
            </p>
            {ev.payload && Object.keys(ev.payload).length > 0 && (
              <p style={{ fontSize: 11, color: 'var(--muted)', marginTop: 3, wordBreak: 'break-all' }}>
                {JSON.stringify(ev.payload)}
              </p>
            )}
          </div>
        ))}
      </div>

      {events.length < total && (
        <div className="load-more">
          <button onClick={loadMore} disabled={loading}>
            {loading ? 'Загрузка...' : `Ещё (${total - events.length})`}
          </button>
        </div>
      )}

      {events.length === 0 && !loading && (
        <p className="empty">Событий пока нет</p>
      )}
    </div>
  )
}
