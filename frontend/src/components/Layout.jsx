import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext.jsx'
import { api } from '../services/api.js'

const LINKS = {
  candidate: [
    ['/candidate', 'Dashboard'],
    ['/jobs', 'Browse jobs'],
    ['/candidate/applications', 'My applications'],
    ['/candidate/interviews', 'My interviews'],
  ],
  recruiter: [
    ['/recruiter', 'Dashboard'],
    ['/recruiter/jobs', 'Jobs'],
    ['/recruiter/applications', 'Applications'],
    ['/recruiter/interviews', 'Interviews'],
    ['/recruiter/availability', 'Availability'],
  ],
}

// Page frame: top navigation bar + the current page below it.
export default function Layout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [unread, setUnread] = useState(0)
  const [menuOpen, setMenuOpen] = useState(false)

  // Check for new notifications every 30 seconds while logged in
  useEffect(() => {
    if (!user) return
    const load = () => api('/notifications/unread-count').then((r) => setUnread(r.unread)).catch(() => {})
    load()
    const timer = setInterval(load, 30000)
    window.addEventListener('notifications:changed', load)
    return () => {
      clearInterval(timer)
      window.removeEventListener('notifications:changed', load)
    }
  }, [user])

  const links = user ? LINKS[user.role] : [['/jobs', 'Browse jobs']]

  return (
    <>
      <header className="topbar">
        <div className="topbar-inner">
          <Link to="/" className="brand"><span>✦</span> TalentForge</Link>
          <button className="menu-toggle" onClick={() => setMenuOpen(!menuOpen)} aria-label="Menu">☰</button>
          <nav className={menuOpen ? 'nav open' : 'nav'} onClick={() => setMenuOpen(false)}>
            {links.map(([to, text]) => (
              <NavLink key={to} to={to} end={to === '/candidate' || to === '/recruiter'}>{text}</NavLink>
            ))}
            {user ? (
              <>
                <NavLink to="/notifications" className="bell">
                  Notifications{unread > 0 && <span className="count">{unread}</span>}
                </NavLink>
                <span className="who">{user.full_name}</span>
                <button className="btn btn-small btn-ghost" onClick={() => { logout(); navigate('/') }}>Log out</button>
              </>
            ) : (
              <>
                <NavLink to="/login" end>Log in</NavLink>
                <Link to="/register" className="btn btn-small">Sign up</Link>
              </>
            )}
          </nav>
        </div>
      </header>
      <main className="container">
        <Outlet />
      </main>
    </>
  )
}
