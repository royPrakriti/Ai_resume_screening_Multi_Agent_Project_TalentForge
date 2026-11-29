import { useEffect, useState } from 'react'
import { ErrorMessage, Loading } from './Feedback.jsx'
import { api } from '../services/api.js'
import { formatDateTime, label } from '../services/format.js'

// Shows Agent 2's slot suggestions (and Agent 3's advice for follow-ups) and lets the recruiter confirm.
// Nothing is booked until the recruiter presses Confirm.
export default function SlotPicker({ applicationId, missedInterviewId, onDone }) {
  const [data, setData] = useState(null)
  const [freeSlots, setFreeSlots] = useState([])
  const [slotId, setSlotId] = useState('')
  const [meeting, setMeeting] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  async function load(refresh = false) {
    setError(null)
    setBusy(true)
    try {
      const path = `/applications/${applicationId}/slot-suggestions${refresh ? '/refresh' : ''}`
      const result = await api(path, { method: refresh ? 'POST' : 'GET' })
      setData(result)
      setSlotId(result.suggestions[0]?.slot_id ? String(result.suggestions[0].slot_id) : '')
      const all = await api('/availability')
      setFreeSlots(all.filter((s) => !s.is_booked && new Date(s.start_at) > new Date()))
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => { load() }, [applicationId])

  const isFollowUp = data?.purpose === 'follow_up'

  async function confirm() {
    setError(null)
    setBusy(true)
    try {
      const body = { slot_id: Number(slotId), meeting_details: meeting }
      if (isFollowUp) await api(`/interviews/${missedInterviewId}/follow-up`, { method: 'POST', body })
      else await api(`/applications/${applicationId}/interviews`, { method: 'POST', body })
      onDone()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  async function closeApplication() {
    if (!window.confirm('Close this application without another interview?')) return
    setBusy(true)
    try {
      await api(`/applications/${applicationId}/close`, { method: 'POST', body: { reason: 'Closed by recruiter' } })
      onDone()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  if (!data) return error ? <ErrorMessage error={error} /> : <Loading text="Preparing slot suggestions…" />
  const rec = data.tracking_recommendation

  return (
    <div className="card highlight-card">
      <h2>{isFollowUp ? 'Missed interview: offer one follow-up?' : data.purpose === 'reschedule' ? 'Choose a new time' : 'Schedule the interview'}</h2>

      {rec && (
        <div className={`alert ${rec.recommended_action === 'offer_follow_up' ? 'alert-info' : 'alert-warning'}`}>
          <strong>Agent 3 recommends: {label(rec.recommended_action)}.</strong> {rec.reason}
          <div className="small">This is advice only. You decide. Only one follow-up is allowed per application.</div>
        </div>
      )}
      {data.message && <p className="muted">{data.message}</p>}

      {data.suggestions.length > 0 && (
        <>
          <h3>Suggested times <span className="muted small">({data.source === 'ai' ? 'ranked by AI' : 'earliest free slots'})</span></h3>
          <div className="slot-list">
            {data.suggestions.map((s) => (
              <label key={s.slot_id} className={`slot ${String(s.slot_id) === slotId ? 'selected' : ''}`}>
                <input type="radio" name="slot" value={s.slot_id} checked={String(s.slot_id) === slotId}
                  onChange={(e) => setSlotId(e.target.value)} />
                <span><strong>#{s.rank} · {formatDateTime(s.start_at)}</strong><br /><span className="small muted">{s.reason}</span></span>
              </label>
            ))}
          </div>
        </>
      )}

      {(data.suggestions.length > 0 || isFollowUp) && freeSlots.length > 0 && (
        <label className="form">Or pick any free slot
          <select value={slotId} onChange={(e) => setSlotId(e.target.value)}>
            <option value="">— choose —</option>
            {freeSlots.map((s) => <option key={s.id} value={s.id}>{formatDateTime(s.start_at)}</option>)}
          </select>
        </label>
      )}

      <div className="form">
        <label>Meeting details (video link or address)
          <input value={meeting} onChange={(e) => setMeeting(e.target.value)} placeholder="https://teams.microsoft.com/..." />
        </label>
      </div>
      <ErrorMessage error={error} />
      <div className="row">
        <button className="btn" disabled={busy || !slotId || meeting.trim().length < 2} onClick={confirm}>
          {isFollowUp ? 'Send follow-up invitation' : 'Confirm and invite candidate'}</button>
        <button className="btn btn-ghost" disabled={busy} onClick={() => load(true)}>
          {isFollowUp && rec?.recommended_action === 'close_application' ? 'Get follow-up slots anyway' : 'Refresh suggestions'}</button>
        <button className="btn btn-danger" disabled={busy} onClick={closeApplication}>Close application</button>
      </div>
    </div>
  )
}
