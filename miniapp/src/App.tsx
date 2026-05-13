import { useState, useEffect, useCallback } from 'react'
import type { MeResponse, Transaction } from './types'
import { fetchMe, buyPlan, toggleAutoRenew, fetchTransactions } from './api'
import { tg, haptic, openLink } from './tg'

tg?.ready()
tg?.expand()

const PLAN_EMOJI: Record<string, string> = {
  monthly: '📅',
  quarterly: '🗓️',
  yearly: '🏆',
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString('ru-RU', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  })
}

function daysLeft(iso: string): number {
  return Math.max(0, Math.ceil((new Date(iso).getTime() - Date.now()) / 86_400_000))
}

type View = 'main' | 'history'

export default function App() {
  const [data, setData] = useState<MeResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [fetchError, setFetchError] = useState(false)
  const [selectedPlan, setSelectedPlan] = useState('monthly')
  const [buying, setBuying] = useState(false)
  const [buyError, setBuyError] = useState('')
  const [view, setView] = useState<View>('main')
  const [transactions, setTransactions] = useState<Transaction[]>([])
  const [historyLoading, setHistoryLoading] = useState(false)

  useEffect(() => {
    fetchMe()
      .then(d => { setData(d); setLoading(false) })
      .catch(() => { setFetchError(true); setLoading(false) })
  }, [])

  const closeHistory = useCallback(() => {
    setView('main')
    tg?.BackButton.hide()
  }, [])

  const openHistory = useCallback(async () => {
    haptic()
    setView('history')
    setHistoryLoading(true)
    tg?.BackButton.show()
    const txns = await fetchTransactions()
    setTransactions(txns)
    setHistoryLoading(false)
  }, [])

  useEffect(() => {
    if (!tg) return
    const _tg = tg
    _tg.BackButton.onClick(closeHistory)
    return () => { _tg.BackButton.offClick(closeHistory) }
  }, [closeHistory])

  const handleBuy = async () => {
    if (buying) return
    haptic()
    setBuying(true)
    setBuyError('')
    try {
      const url = await buyPlan(selectedPlan)
      haptic('success')
      openLink(url)
    } catch {
      haptic('error')
      setBuyError('Ошибка платёжной системы. Попробуй ещё раз.')
    } finally {
      setBuying(false)
    }
  }

  const handleToggleAutoRenew = async () => {
    if (!data?.subscription) return
    haptic()
    try {
      const newVal = await toggleAutoRenew()
      setData(prev =>
        prev?.subscription
          ? { ...prev, subscription: { ...prev.subscription, auto_renew: newVal } }
          : prev
      )
    } catch {
      haptic('error')
    }
  }

  if (loading) {
    return (
      <div className="screen screen--center">
        <div className="spinner" />
      </div>
    )
  }

  if (fetchError || !data) {
    return (
      <div className="screen screen--center">
        <p className="muted" style={{ textAlign: 'center', lineHeight: 1.7 }}>
          Не удалось загрузить данные.<br />Попробуй перезапустить.
        </p>
      </div>
    )
  }

  const { subscription: sub, channel, plans } = data

  if (view === 'history') {
    return (
      <div className="screen">
        <h2 className="page-title">История платежей</h2>

        {historyLoading && (
          <div style={{ display: 'flex', justifyContent: 'center', padding: '32px 0' }}>
            <div className="spinner" />
          </div>
        )}

        {!historyLoading && transactions.length === 0 && (
          <p className="muted" style={{ textAlign: 'center', padding: '40px 0' }}>
            Платежей пока нет
          </p>
        )}

        <div className="list">
          {transactions.map(tx => (
            <div className="card tx-row" key={tx.id}>
              <div>
                <p className="tx-kind">
                  {tx.kind === 'initial'
                    ? 'Первичная'
                    : tx.kind === 'recurrent'
                    ? 'Рекуррент'
                    : 'Ручная'}
                </p>
                <p className="muted" style={{ fontSize: 12, marginTop: 2 }}>
                  {formatDate(tx.created_at)}
                </p>
              </div>
              <div style={{ textAlign: 'right' }}>
                <p className="tx-amount">{tx.amount} ₽</p>
                <p className={`tx-status--${tx.status}`} style={{ fontSize: 11, marginTop: 2 }}>
                  {tx.status}
                </p>
              </div>
            </div>
          ))}
        </div>
      </div>
    )
  }

  return (
    <div className="screen">
      {/* Channel header */}
      <div className="channel-header">
        <div className="channel-avatar">{channel.title.slice(0, 2).toUpperCase()}</div>
        <div>
          <p className="channel-name">{channel.title}</p>
          <p className="muted" style={{ fontSize: 13, marginTop: 2 }}>Приватный канал</p>
        </div>
      </div>

      {sub ? (
        <>
          {/* Status card */}
          <div className="card status-card">
            <div className={`status-badge status-badge--${sub.status}`}>
              {sub.status === 'active' ? '● Активна' : '● Grace период'}
            </div>

            <div className="days-left">
              <span className="days-number">{daysLeft(sub.expiry_date)}</span>
              <span className="muted" style={{ fontSize: 16 }}>дней осталось</span>
            </div>

            <p className="muted" style={{ fontSize: 14, marginBottom: 4 }}>
              Действует до {formatDate(sub.expiry_date)}
            </p>
            <p className="plan-text">
              {PLAN_EMOJI[sub.plan] ?? ''} {plans.find(p => p.id === sub.plan)?.label ?? sub.plan}
            </p>
          </div>

          {/* Auto-renew toggle */}
          <div className="card">
            <div className="toggle-row">
              <div>
                <p style={{ fontSize: 15, fontWeight: 500 }}>Автопродление</p>
                <p className="muted" style={{ fontSize: 12, marginTop: 3 }}>
                  Списание за 24ч до истечения
                </p>
              </div>
              <button
                className={`toggle ${sub.auto_renew ? 'toggle--on' : ''}`}
                onClick={handleToggleAutoRenew}
                aria-label="Переключить автопродление"
              />
            </div>
          </div>

          <button className="btn btn--secondary" onClick={openHistory}>
            История платежей
          </button>
        </>
      ) : (
        <>
          {/* Plan selector */}
          <p className="section-label">Выбери тариф</p>

          <div className="list">
            {plans.map(plan => (
              <button
                key={plan.id}
                className={`plan-card ${selectedPlan === plan.id ? 'plan-card--selected' : ''}`}
                onClick={() => { haptic(); setSelectedPlan(plan.id) }}
              >
                <span className="plan-emoji">{PLAN_EMOJI[plan.id] ?? '📦'}</span>
                <span className="plan-label">{plan.label}</span>
                <span className="plan-price">{plan.price} ₽</span>
              </button>
            ))}
          </div>

          {buyError && <p className="buy-error">{buyError}</p>}

          <div style={{ marginTop: 'auto', paddingTop: 8 }}>
            <button className="btn btn--primary" onClick={handleBuy} disabled={buying}>
              {buying
                ? 'Загрузка...'
                : `Подписаться за ${plans.find(p => p.id === selectedPlan)?.price ?? '—'} ₽`}
            </button>
          </div>
        </>
      )}
    </div>
  )
}
