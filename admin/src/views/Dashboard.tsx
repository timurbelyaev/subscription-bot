import { useEffect, useState } from 'react'
import {
  AreaChart,
  Area,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
} from 'recharts'
import { fetchStats } from '../api'
import type { StatsResponse } from '../types'

function fmt(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`
  return String(Math.round(n))
}

function fmtRub(n: number): string {
  return `${fmt(n)} ₽`
}

interface StatCardProps {
  label: string
  value: string
  accent?: boolean
}

function StatCard({ label, value, accent }: StatCardProps) {
  return (
    <div className="stat-card">
      <p className="stat-label">{label}</p>
      <p className={`stat-value ${accent ? 'stat-value--accent' : ''}`}>{value}</p>
    </div>
  )
}

const tooltipStyle = {
  backgroundColor: 'rgba(11,13,20,0.95)',
  border: '1px solid rgba(255,255,255,0.08)',
  borderRadius: 10,
  color: '#f0f2f8',
  fontSize: 12,
}

export default function Dashboard() {
  const [stats, setStats] = useState<StatsResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(false)

  useEffect(() => {
    fetchStats()
      .then(s => { setStats(s); setLoading(false) })
      .catch(() => { setError(true); setLoading(false) })
  }, [])

  if (loading) {
    return (
      <div className="screen screen--center">
        <div className="spinner" />
      </div>
    )
  }

  if (error || !stats) {
    return (
      <div className="screen screen--center">
        <p className="muted">Не удалось загрузить статистику</p>
      </div>
    )
  }

  return (
    <div className="screen">
      <p className="page-title">Панель управления</p>

      <div className="stats-grid">
        <StatCard label="Активных" value={String(stats.active_subscribers)} accent />
        <StatCard label="MRR" value={fmtRub(stats.mrr)} />
        <StatCard label="ARR" value={fmtRub(stats.arr)} />
        <StatCard label="Новых /30д" value={String(stats.new_this_month)} />
        <StatCard label="Выручка /30д" value={fmtRub(stats.revenue_this_month)} />
        <StatCard label="Churn" value={`${stats.churn_rate}%`} />
        <StatCard label="LTV" value={fmtRub(stats.ltv)} />
        <StatCard label="Конверсия" value={`${stats.conversion_rate}%`} />
      </div>

      {stats.growth.length > 0 && (
        <div className="chart-card">
          <p className="chart-title">Новые подписчики</p>
          <ResponsiveContainer width="100%" height={160}>
            <AreaChart data={stats.growth} margin={{ top: 0, right: 8, bottom: 0, left: -20 }}>
              <defs>
                <linearGradient id="subGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#7c5cbf" stopOpacity={0.4} />
                  <stop offset="95%" stopColor="#7c5cbf" stopOpacity={0} />
                </linearGradient>
              </defs>
              <XAxis dataKey="month" tick={{ fontSize: 10, fill: 'rgba(240,242,248,0.45)' }} tickLine={false} axisLine={false} />
              <YAxis tick={{ fontSize: 10, fill: 'rgba(240,242,248,0.45)' }} tickLine={false} axisLine={false} allowDecimals={false} />
              <Tooltip contentStyle={tooltipStyle} />
              <Area type="monotone" dataKey="subscribers" stroke="#7c5cbf" strokeWidth={2} fill="url(#subGrad)" dot={false} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}

      {stats.revenue_by_month.length > 0 && (
        <div className="chart-card">
          <p className="chart-title">Выручка по месяцам (₽)</p>
          <ResponsiveContainer width="100%" height={160}>
            <BarChart data={stats.revenue_by_month} margin={{ top: 0, right: 8, bottom: 0, left: -20 }}>
              <XAxis dataKey="month" tick={{ fontSize: 10, fill: 'rgba(240,242,248,0.45)' }} tickLine={false} axisLine={false} />
              <YAxis tick={{ fontSize: 10, fill: 'rgba(240,242,248,0.45)' }} tickLine={false} axisLine={false} />
              <Tooltip contentStyle={tooltipStyle} formatter={(v: number) => [`${fmt(v)} ₽`, 'Выручка']} />
              <Bar dataKey="revenue" fill="#7c5cbf" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  )
}
