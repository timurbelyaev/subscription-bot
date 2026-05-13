import { useEffect, useState } from 'react'
import { fetchAdmins, addAdmin, removeAdmin } from '../api'
import type { AdminRow } from '../types'
import { haptic } from '../tg'

export default function Admins() {
  const [admins, setAdmins] = useState<AdminRow[]>([])
  const [loading, setLoading] = useState(true)
  const [newTgId, setNewTgId] = useState('')
  const [newRole, setNewRole] = useState('manager')
  const [adding, setAdding] = useState(false)
  const [error, setError] = useState('')

  const reload = () =>
    fetchAdmins()
      .then(r => { setAdmins(r.admins); setLoading(false) })
      .catch(() => setLoading(false))

  useEffect(() => { reload() }, [])

  const handleAdd = async () => {
    const id = parseInt(newTgId)
    if (!id) { setError('Введи корректный Telegram ID'); return }
    setAdding(true)
    setError('')
    try {
      await addAdmin(id, newRole)
      haptic('success')
      setNewTgId('')
      await reload()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Ошибка')
      haptic('error')
    } finally {
      setAdding(false)
    }
  }

  const handleRemove = async (tgId: number) => {
    if (!confirm(`Удалить администратора #${tgId}?`)) return
    haptic()
    try {
      await removeAdmin(tgId)
      haptic('success')
      await reload()
    } catch (e) {
      alert(e instanceof Error ? e.message : 'Ошибка')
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

  return (
    <div className="screen">
      <p className="page-title">Администраторы</p>

      <div className="list">
        {admins.map(a => (
          <div className="card" key={a.tg_id} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <div>
              <p style={{ fontWeight: 500, fontSize: 15 }}>#{a.tg_id}</p>
              {a.added_by && <p className="muted" style={{ fontSize: 12, marginTop: 2 }}>добавил #{a.added_by}</p>}
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <span className={`badge badge--${a.role}`}>{a.role}</span>
              {a.role !== 'owner' && (
                <button
                  className="btn btn--danger btn--sm"
                  style={{ padding: '4px 10px', fontSize: 12 }}
                  onClick={() => handleRemove(a.tg_id)}
                >
                  ✕
                </button>
              )}
            </div>
          </div>
        ))}
      </div>

      <p className="section-label" style={{ marginTop: 8 }}>Добавить администратора</p>

      <div className="card">
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          <input
            className="input"
            type="number"
            placeholder="Telegram ID"
            value={newTgId}
            onChange={e => setNewTgId(e.target.value)}
          />
          <select className="select" value={newRole} onChange={e => setNewRole(e.target.value)}>
            <option value="manager">manager</option>
            <option value="owner">owner</option>
          </select>
          {error && <p className="error-text">{error}</p>}
          <button className="btn btn--primary" onClick={handleAdd} disabled={adding}>
            {adding ? 'Добавление...' : 'Добавить'}
          </button>
        </div>
      </div>
    </div>
  )
}
