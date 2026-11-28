import { useEffect, useState } from 'react'
import { Empty, ErrorMessage, Loading, Success } from '../../components/Feedback.jsx'
import { api } from '../../services/api.js'
import { formatDateTime } from '../../services/format.js'

// The recruiter manages interview availability manually. Times are entered in your local time
// and sent to the backend in UTC.
export default function AvailabilityManagement() {
  const [slots, setSlots] = useState(null)
  const [form, setForm] = useState({ date: '', time: '10:00', minutes: 60 })
  const [error, setError] = useState(null)
  const [message, setMessage] = useState('')

  const load = () => api('/availability').then(setSlots).catch(setError)
  useEffect(() => { load() }, [])

  async function add(event) {
    event.preventDefault()
    setError(null)
    setMessage('')
    const start = new Date(`${form.date}T${form.time}`)
    const end = new Date(start.getTime() + Number(form.minutes) * 60000)
    try {
      await api('/availability', { method: 'POST', body: { start_at: start.toISOString(), end_at: end.toISOString() } })
      setMessage(`Slot added: ${formatDateTime(start)}`)
      load()
    } catch (err) {
      setError(err)
    }
  }

  async function remove(slot) {
    if (!window.confirm(`Remove the slot on ${formatDateTime(slot.start_at)}?`)) return
    try {
      await api(`/availability/${slot.id}`, { method: 'DELETE' })
      load()
    } catch (err) {
      setError(err)
    }
  }

  const upcoming = slots?.filter((s) => new Date(s.end_at) > new Date()) || []

  return (
    <>
      <h1>Interview availability</h1>
      <div className="card">
        <h2>Add a slot</h2>
        <form className="form form-inline" onSubmit={add}>
          <label>Date<input type="date" required value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} /></label>
          <label>Start time<input type="time" required value={form.time} onChange={(e) => setForm({ ...form, time: e.target.value })} /></label>
          <label>Length<select value={form.minutes} onChange={(e) => setForm({ ...form, minutes: e.target.value })}>
            {[30, 45, 60, 90, 120].map((m) => <option key={m} value={m}>{m} minutes</option>)}
          </select></label>
          <button className="btn">Add slot</button>
        </form>
        <Success text={message} />
        <ErrorMessage error={error} />
      </div>

      <h2>Upcoming slots</h2>
      {!slots ? <Loading /> : upcoming.length === 0 ? <Empty text="No upcoming slots. Add some so interviews can be scheduled." /> : (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Start</th><th>End</th><th>Status</th><th></th></tr></thead>
            <tbody>
              {upcoming.map((s) => (
                <tr key={s.id}>
                  <td>{formatDateTime(s.start_at)}</td>
                  <td>{new Date(s.end_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</td>
                  <td>{s.is_booked ? <span className="badge badge-blue">Booked</span> : <span className="badge badge-green">Free</span>}</td>
                  <td className="actions">{!s.is_booked && <button className="btn btn-small btn-ghost" onClick={() => remove(s)}>Remove</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
