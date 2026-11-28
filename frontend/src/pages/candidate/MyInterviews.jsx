import { useEffect, useState } from 'react'
import { Badge, Empty, ErrorMessage, Loading } from '../../components/Feedback.jsx'
import { api } from '../../services/api.js'
import { formatDateTime, label } from '../../services/format.js'

export default function MyInterviews() {
  const [items, setItems] = useState(null)
  const [error, setError] = useState(null)
  const [busyId, setBusyId] = useState(null)

  const load = () => api('/interviews/mine').then(setItems).catch(setError)
  useEffect(() => { load() }, [])

  async function respond(id, response) {
    if (response === 'decline' && !window.confirm('Decline this interview? This cannot be undone.')) return
    setBusyId(id)
    setError(null)
    try {
      await api(`/interviews/${id}/respond`, { method: 'POST', body: { response } })
      await load()
    } catch (err) {
      setError(err)
    } finally {
      setBusyId(null)
    }
  }

  const pending = items?.filter((i) => ['invited', 'accepted'].includes(i.status)) || []
  const history = items?.filter((i) => !['invited', 'accepted'].includes(i.status)) || []

  return (
    <>
      <h1>My interviews</h1>
      <ErrorMessage error={error} />
      {!items ? <Loading /> : (
        <>
          <h2>Upcoming</h2>
          {pending.length === 0 ? <Empty text="No upcoming interviews." /> : (
            <div className="grid">
              {pending.map((i) => (
                <div className="card" key={i.id}>
                  <div className="row-between"><h3>{i.job.title}</h3><Badge value={i.status} /></div>
                  {i.attempt_type !== 'initial' && <p className="muted small">{label(i.attempt_type)} interview</p>}
                  <p><strong>{formatDateTime(i.start_at)}</strong> – {new Date(i.end_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</p>
                  <p className="muted">Where: {i.meeting_details}</p>
                  {i.can_respond && (
                    <div className="row">
                      <button className="btn" disabled={busyId === i.id} onClick={() => respond(i.id, 'accept')}>Accept</button>
                      <button className="btn btn-danger" disabled={busyId === i.id} onClick={() => respond(i.id, 'decline')}>Decline</button>
                    </div>
                  )}
                  {i.status === 'invited' && !i.can_respond && <p className="muted">The response time has passed.</p>}
                  {i.status === 'accepted' && <p className="muted">You accepted this interview. Good luck!</p>}
                </div>
              ))}
            </div>
          )}

          <h2>History</h2>
          {history.length === 0 ? <Empty text="No past interviews." /> : (
            <div className="table-wrap">
              <table>
                <thead><tr><th>Job</th><th>When</th><th>Type</th><th>Status</th></tr></thead>
                <tbody>
                  {history.map((i) => (
                    <tr key={i.id}>
                      <td>{i.job.title}</td><td>{formatDateTime(i.start_at)}</td>
                      <td>{label(i.attempt_type)}</td><td><Badge value={i.status} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </>
  )
}
