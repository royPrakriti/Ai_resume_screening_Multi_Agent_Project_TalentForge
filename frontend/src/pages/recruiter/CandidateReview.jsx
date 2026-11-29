import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Badge, ErrorMessage, Loading, Success } from '../../components/Feedback.jsx'
import { RecommendationView, ReportView } from '../../components/ScreeningReport.jsx'
import SlotPicker from '../../components/SlotPicker.jsx'
import { api, downloadFile } from '../../services/api.js'
import { fileSize, formatDate, formatDateTime, label } from '../../services/format.js'

export default function CandidateReview() {
  const { applicationId } = useParams()
  const [app, setApp] = useState(null)
  const [runs, setRuns] = useState([])
  const [selectedRun, setSelectedRun] = useState(null)
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [message, setMessage] = useState('')

  const load = useCallback(async () => {
    try {
      const [detail, history] = await Promise.all([
        api(`/applications/${applicationId}`), api(`/applications/${applicationId}/screenings`)])
      setApp(detail)
      setRuns(history)
      setSelectedRun(detail.latest_screening) // history buttons can show an older run
    } catch (err) {
      setError(err)
    }
  }, [applicationId])

  useEffect(() => { load() }, [load])

  // While screening runs in the background, check again every 5 seconds
  useEffect(() => {
    if (app?.pending_step !== 'screening' || app?.screening_state.stalled) return
    const timer = setInterval(load, 5000)
    return () => clearInterval(timer)
  }, [app, load])

  async function act(action) {
    setBusy(true)
    setError(null)
    setMessage('')
    try {
      await action()
      await load()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  const decide = (decision) => act(async () => {
    if (decision === 'do_not_proceed' && !window.confirm('Decide not to proceed? The candidate will be informed.')) return
    await api(`/applications/${applicationId}/review`, { method: 'POST', body: { decision, note: note || null } })
    setNote('')
    setMessage(decision === 'proceed' ? 'Approved for interview. Choose a slot below.' : `Decision saved: ${label(decision)}.`)
  })

  const rescreen = () => act(async () => {
    await api(`/applications/${applicationId}/rescreen`, { method: 'POST' })
    setMessage('Re-screening started. A new run will appear shortly; earlier runs are kept.')
  })

  const viewRun = (id) => api(`/screenings/${id}`).then(setSelectedRun).catch(setError)

  if (!app) return error ? <ErrorMessage error={error} /> : <Loading />
  const { candidate, screening_state: ss } = app
  const latestInterview = app.interviews[0]
  const canDecide = app.pending_step === 'review'

  return (
    <>
      <Link to="/recruiter/applications" className="muted small">← Applications</Link>
      <div className="page-head">
        <div>
          <h1>{candidate.full_name}</h1>
          <p className="muted">{app.job.title} · applied {formatDate(app.created_at)}</p>
        </div>
        <Badge value={app.status} />
      </div>
      <Success text={message} />
      <ErrorMessage error={error} />

      <div className="two-col">
        <div>
          {/* ---- screening progress ---- */}
          {app.pending_step === 'screening' && (ss.stalled ? (
            <div className="alert alert-error">
              Screening could not be completed after {ss.attempts} attempts ({ss.last_error}).{' '}
              <button className="btn btn-small" disabled={busy} onClick={rescreen}>Retry screening</button>
            </div>
          ) : (
            <div className="alert alert-info">AI screening in progress… this page updates automatically.</div>
          ))}

          {/* ---- human decision ---- */}
          {canDecide && (
            <div className="card highlight-card">
              <h2>Your decision</h2>
              <p className="muted small">The AI never rejects anyone. Choose what happens next.</p>
              <textarea rows="2" placeholder="Optional note (kept in the decision history)" value={note}
                onChange={(e) => setNote(e.target.value)} />
              <div className="row">
                <button className="btn" disabled={busy} onClick={() => decide('proceed')}>Proceed to interview</button>
                <button className="btn btn-ghost" disabled={busy} onClick={() => decide('hold')}>Hold</button>
                <button className="btn btn-danger" disabled={busy} onClick={() => decide('do_not_proceed')}>Do not proceed</button>
                <button className="btn btn-ghost" disabled={busy} onClick={rescreen}>Re-screen</button>
              </div>
            </div>
          )}

          {/* ---- scheduling / follow-up ---- */}
          {app.pending_step === 'confirm_slot' && (
            <SlotPicker key={app.updated_at} applicationId={app.id}
              missedInterviewId={latestInterview?.id} onDone={() => { setMessage('Done.'); load() }} />
          )}

          {selectedRun && <RecommendationView run={selectedRun} />}
          {selectedRun && <ReportView run={selectedRun} />}
        </div>

        <aside>
          <div className="card">
            <h3>Candidate</h3>
            <dl className="facts">
              <dt>Email</dt><dd>{candidate.email}</dd>
              {candidate.headline && <><dt>Headline</dt><dd>{candidate.headline}</dd></>}
              {candidate.location && <><dt>Location</dt><dd>{candidate.location}</dd></>}
              {candidate.years_experience != null && <><dt>Experience</dt><dd>{candidate.years_experience} years</dd></>}
            </dl>
            {app.resume && (
              <button className="btn btn-small btn-ghost" onClick={() => downloadFile(`/applications/${app.id}/resume`, app.resume.original_filename)}>
                Download resume ({fileSize(app.resume.size_bytes)})</button>
            )}
          </div>

          <div className="card">
            <h3>Screening history</h3>
            {runs.length === 0 ? <p className="muted">No runs yet.</p> : runs.map((r) => (
              <button key={r.id} className={`run ${selectedRun?.id === r.id ? 'active' : ''}`} onClick={() => viewRun(r.id)}>
                Run #{r.run_number} <Badge value={r.status} /> {r.category && <Badge value={r.category} />}
                <div className="small muted">{formatDateTime(r.created_at)}</div>
              </button>
            ))}
          </div>

          <div className="card">
            <h3>Decision history</h3>
            {app.reviews.length === 0 ? <p className="muted">No decisions yet.</p> : (
              <ul className="timeline">{app.reviews.map((r) => (
                <li key={r.id}><Badge value={r.decision === 'proceed' ? 'completed' : r.decision === 'hold' ? 'on_hold' : 'not_proceeding'}>{label(r.decision)}</Badge>
                  <span className="small muted"> {formatDateTime(r.created_at)}</span>{r.note && <p className="small">{r.note}</p>}</li>
              ))}</ul>
            )}
          </div>

          <div className="card">
            <h3>Interviews</h3>
            {app.interviews.length === 0 ? <p className="muted">None yet.</p> : (
              <ul className="timeline">{app.interviews.map((i) => (
                <li key={i.id}><Badge value={i.status} /> <strong>{label(i.attempt_type)}</strong>
                  <div className="small">{formatDateTime(i.start_at)}</div>
                  {i.outcome_overdue && <div className="small danger">Outcome overdue</div>}</li>
              ))}</ul>
            )}
            <Link to={`/recruiter/interviews?application_id=${app.id}`} className="small">Manage interviews →</Link>
            <p className="small muted">Follow-ups used: {app.follow_up_count} of 1</p>
          </div>
        </aside>
      </div>
    </>
  )
}
