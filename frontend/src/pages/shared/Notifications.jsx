import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Empty, ErrorMessage, Loading } from '../../components/Feedback.jsx'
import { api } from '../../services/api.js'
import { formatDateTime } from '../../services/format.js'

export default function Notifications() {
  const [items, setItems] = useState(null)
  const [error, setError] = useState(null)

  const load = () => api('/notifications?page_size=100').then((r) => setItems(r.items)).catch(setError)
  useEffect(() => { load() }, [])

  async function markRead(n) {
    if (n.is_read) return
    await api(`/notifications/${n.id}/read`, { method: 'POST' }).catch(() => {})
    window.dispatchEvent(new Event('notifications:changed'))
    load()
  }

  async function readAll() {
    await api('/notifications/read-all', { method: 'POST' }).catch(setError)
    window.dispatchEvent(new Event('notifications:changed'))
    load()
  }

  return (
    <>
      <div className="page-head">
        <h1>Notifications</h1>
        {items?.some((n) => !n.is_read) && <button className="btn btn-ghost" onClick={readAll}>Mark all as read</button>}
      </div>
      <ErrorMessage error={error} />
      {!items ? <Loading /> : items.length === 0 ? <Empty text="No notifications yet." /> : (
        <ul className="notifications">
          {items.map((n) => (
            <li key={n.id} className={n.is_read ? '' : 'unread'} onClick={() => markRead(n)}>
              <div className="row-between"><strong>{n.title}</strong><span className="muted small">{formatDateTime(n.created_at)}</span></div>
              <p>{n.message}</p>
              {n.link && <Link to={n.link} className="small">Open →</Link>}
            </li>
          ))}
        </ul>
      )}
    </>
  )
}
