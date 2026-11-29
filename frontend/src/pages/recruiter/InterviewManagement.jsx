import { Fragment, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Badge, Empty, ErrorMessage, Loading, Success } from '../../components/Feedback.jsx'
import { api, query } from '../../services/api.js'
import { formatDateTime, label } from '../../services/format.js'

const VIEWS = { pending: 'Pending', missed: 'Missed', all: 'All' }

export default function InterviewManagement() {
  const [params, setParams] = useSearchParams()
  const view = params.get('view') || (params.get('application_id') ? 'all' : 'pending')
  const [data, setData] = useState(null)
  const [open, setOpen] = useState(null) // interview detail shown under its row
  const [error, setError] = useState(null)
  const [message, setMessage] = useState('')

  const load = () => api(`/interviews${query({
    pending: view === 'pending' ? 'true' : '', missed: view === 'missed' ? 'true' : '',
    application_id: params.get('application_id') || '', page_size: 100,
  })}`).then(setData).catch(setError)

  useEffect(() => { load() }, [params])

  async function act(path, body, success) {
    setError(null)
    setMessage('')
    try {
      await api(path, { method: 'POST', body })
      setMessage(success)
      setOpen(null)
      load()
    } catch (err) {
      setError(err)
    }
  }

  const outcome = (i, value) => {
    const notes = window.prompt(`Record "${label(value)}". Optional notes:`, '')
    if (notes === null) return
    act(`/interviews/${i.id}/outcome`, { outcome: value, notes: notes || null }, `Outcome recorded: ${label(value)}.`)
  }
  const withReason = (i, action, text) => {
    const reason = window.prompt(`${text} — reason:`)
    if (reason) act(`/interviews/${i.id}/${action}`, { reason },
      action === 'reschedule' ? 'Rescheduled. Pick the new time on the application page.' : 'Interview cancelled.')
  }
  const toggle = async (i) => {
    if (open?.id === i.id) return setOpen(null)
    setOpen(await api(`/interviews/${i.id}`))
  }

  const started = (i) => new Date(i.start_at) <= new Date()

  return (
    <>
      <div className="page-head">
        <h1>Interviews</h1>
        <div className="tabs">
          {Object.entries(VIEWS).map(([key, text]) => (
            <button key={key} className={view === key ? 'active' : ''} onClick={() => setParams({ view: key })}>{text}</button>
          ))}
        </div>
      </div>
      <Success text={message} />
      <ErrorMessage error={error} />
      {!data ? <Loading /> : data.items.length === 0 ? <Empty text="No interviews here." /> : (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Candidate</th><th>When</th><th>Type</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>
              {data.items.map((i) => (
                <Fragment key={i.id}>
                  <tr>
                    <td><Link to={`/recruiter/applications/${i.application_id}`}><strong>{i.candidate.full_name}</strong></Link>
                      <div className="muted small">{i.job.title}</div></td>
                    <td>{formatDateTime(i.start_at)}</td>
                    <td>{label(i.attempt_type)}</td>
                    <td><Badge value={i.status} />{i.outcome_overdue && <div className="small danger">Outcome overdue</div>}</td>
                    <td className="actions">
                      {i.status === 'accepted' && started(i) && <>
                        <button className="btn btn-small" onClick={() => outcome(i, 'completed')}>Completed</button>
                        <button className="btn btn-small btn-danger" onClick={() => outcome(i, 'no_show')}>No-show</button>
                      </>}
                      {['invited', 'accepted'].includes(i.status) && <>
                        <button className="btn btn-small btn-ghost" onClick={() => withReason(i, 'reschedule', 'Reschedule')}>Reschedule</button>
                        <button className="btn btn-small btn-ghost" onClick={() => withReason(i, 'cancel', 'Cancel')}>Cancel</button>
                      </>}
                      {i.follow_up_eligible && <Link className="btn btn-small" to={`/recruiter/applications/${i.application_id}`}>Follow-up…</Link>}
                      <button className="btn btn-small btn-ghost" onClick={() => toggle(i)}>{open?.id === i.id ? 'Hide' : 'History'}</button>
                    </td>
                  </tr>
                  {open?.id === i.id && (
                    <tr className="detail-row"><td colSpan="5">
                      {open.ai_tracking_note && (
                        <div className="alert alert-info">
                          <strong>Agent 3:</strong> {open.ai_tracking_note.situation_summary} Recommends{' '}
                          <strong>{label(open.ai_tracking_note.recommended_action)}</strong> — {open.ai_tracking_note.reason}
                          {open.ai_tracking_note.draft_message_to_candidate && <p className="small">Draft message: “{open.ai_tracking_note.draft_message_to_candidate}”</p>}
                        </div>
                      )}
                      <p className="small"><strong>Meeting:</strong> {open.meeting_details}
                        {open.outcome_notes && <> · <strong>Notes:</strong> {open.outcome_notes}</>}
                        {open.cancel_reason && <> · <strong>Reason:</strong> {open.cancel_reason}</>}</p>
                      <ul className="timeline">{open.events.map((e) => (
                        <li key={e.id}><strong>{label(e.event_type)}</strong> by {e.actor}
                          {e.to_status && e.from_status !== e.to_status && <> ({label(e.from_status || 'new')} → {label(e.to_status)})</>}
                          <span className="muted small"> · {formatDateTime(e.created_at)}</span></li>
                      ))}</ul>
                    </td></tr>
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
