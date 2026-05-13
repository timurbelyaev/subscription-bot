import { useState, useCallback, useRef } from 'react'
import { fetchUsers } from '../api'
import type { UserRow } from '../types'
import { haptic } from '../tg'

const PAGE = 30

function displayName(u: UserRow): string {
  if (u.first_name) return u.first_name + (u.username ? ` @${u.username}` : '')
  if (u.username) return `@${u.username}`
  return `#${u.tg_id}`
}

function StatusBadge({ status }: { status: string | undefined }) {
  if (!status) return <span className="badge badge--expired">нет подписки</span>
  return <span className={`badge badge--${status}`}>{status}</span>
}

interface Props {
  onSelectUser: (tgId: number) => void
}

export default function Users({ onSelectUser }: Props) {
  const [q, setQ] = useState('')
  const [users, setUsers] = useState<UserRow[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(false)
  const [searched, setSearched] = useState(false)
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  const search = useCallback((query: string, offset = 0) => {
    setLoading(true)
    fetchUsers(query, PAGE, offset)
      .then(r => {
        setUsers(offset === 0 ? r.users : prev => [...prev, ...r.users])
        setTotal(r.total)
        setSearched(true)
        setLoading(false)
      })
      .catch(() => setLoading(false))
  }, [])

  const handleInput = (val: string) => {
    setQ(val)
    if (debounceRef.current) clearTimeout(debounceRef.current)
    debounceRef.current = setTimeout(() => search(val, 0), 350)
  }

  const loadMore = () => search(q, users.length)

  return (
    <div className="screen">
      <p className="page-title">Пользователи</p>

      <div className="search-bar">
        <span style={{ color: 'var(--muted)', fontSize: 18 }}>🔍</span>
        <input
          className="search-input"
          placeholder="Имя, @username или tg_id..."
          value={q}
          onChange={e => handleInput(e.target.value)}
          onFocus={() => { if (!searched) search('', 0) }}
        />
        {loading && <div className="spinner" style={{ width: 18, height: 18, borderWidth: 2, flexShrink: 0 }} />}
      </div>

      {searched && (
        <p className="section-label">{total} пользователей</p>
      )}

      <div className="list">
        {users.map(u => (
          <button
            key={u.tg_id}
            className="user-row"
            onClick={() => { haptic(); onSelectUser(u.tg_id) }}
          >
            <div style={{ overflow: 'hidden' }}>
              <p className="user-name" style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                {displayName(u)}
              </p>
              <p className="user-id">#{u.tg_id}</p>
            </div>
            <StatusBadge status={u.subscription?.status} />
          </button>
        ))}
      </div>

      {users.length > 0 && users.length < total && (
        <div className="load-more">
          <button onClick={loadMore} disabled={loading}>
            {loading ? 'Загрузка...' : `Ещё (${total - users.length})`}
          </button>
        </div>
      )}

      {searched && users.length === 0 && !loading && (
        <p className="empty">Ничего не найдено</p>
      )}
    </div>
  )
}
