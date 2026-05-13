import { useState, useEffect, useCallback } from 'react'
import { tg } from './tg'
import Dashboard from './views/Dashboard'
import Users from './views/Users'
import UserCard from './views/UserCard'
import AuditLog from './views/AuditLog'
import Admins from './views/Admins'
import { fetchAdmins } from './api'

tg?.ready()
tg?.expand()

export type Tab = 'dashboard' | 'users' | 'audit' | 'admins'

interface AdminInfo {
  viewerRole: string
}

export default function App() {
  const [tab, setTab] = useState<Tab>('dashboard')
  const [selectedUser, setSelectedUser] = useState<number | null>(null)
  const [adminInfo, setAdminInfo] = useState<AdminInfo | null>(null)
  const [authError, setAuthError] = useState(false)

  useEffect(() => {
    fetchAdmins()
      .then(r => setAdminInfo({ viewerRole: r.viewer_role }))
      .catch(() => setAuthError(true))
  }, [])

  const openUser = useCallback((tgId: number) => {
    setSelectedUser(tgId)
    tg?.BackButton.show()
  }, [])

  const closeUser = useCallback(() => {
    setSelectedUser(null)
    tg?.BackButton.hide()
  }, [])

  useEffect(() => {
    if (!tg) return
    const _tg = tg
    _tg.BackButton.onClick(closeUser)
    return () => { _tg.BackButton.offClick(closeUser) }
  }, [closeUser])

  if (authError) {
    return (
      <div className="screen screen--center">
        <p className="muted" style={{ textAlign: 'center', lineHeight: 1.7 }}>
          Нет доступа.<br />Только администраторы могут открыть эту панель.
        </p>
      </div>
    )
  }

  if (adminInfo === null) {
    return (
      <div className="screen screen--center">
        <div className="spinner" />
      </div>
    )
  }

  const isOwner = adminInfo.viewerRole === 'owner'

  if (selectedUser !== null) {
    return <UserCard tgId={selectedUser} onBack={closeUser} />
  }

  return (
    <>
      {tab === 'dashboard' && <Dashboard />}
      {tab === 'users' && <Users onSelectUser={openUser} />}
      {tab === 'audit' && <AuditLog />}
      {tab === 'admins' && isOwner && <Admins />}

      <nav className="tab-bar">
        <button className={`tab-btn ${tab === 'dashboard' ? 'tab-btn--active' : ''}`} onClick={() => setTab('dashboard')}>
          <span className="tab-icon">📊</span>
          <span>Статистика</span>
        </button>
        <button className={`tab-btn ${tab === 'users' ? 'tab-btn--active' : ''}`} onClick={() => setTab('users')}>
          <span className="tab-icon">👥</span>
          <span>Юзеры</span>
        </button>
        <button className={`tab-btn ${tab === 'audit' ? 'tab-btn--active' : ''}`} onClick={() => setTab('audit')}>
          <span className="tab-icon">📋</span>
          <span>Аудит</span>
        </button>
        {isOwner && (
          <button className={`tab-btn ${tab === 'admins' ? 'tab-btn--active' : ''}`} onClick={() => setTab('admins')}>
            <span className="tab-icon">🔑</span>
            <span>Админы</span>
          </button>
        )}
      </nav>
    </>
  )
}
