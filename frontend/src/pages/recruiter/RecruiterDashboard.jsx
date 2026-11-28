import { Fragment, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ErrorMessage, Loading } from '../../components/Feedback.jsx'
import { api } from '../../services/api.js'
import { label } from '../../services/format.js'

export default function RecruiterDashboard() {
  const [data, setData] = useState(null)
  const [aiMode, setAiMode] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    api('/dashboard/recruiter').then(setData).catch(setError)
    api('/health').then((h) => setAiMode(h.ai_provider)).catch(() => {})
  }, [])

  if (error) return <ErrorMessage error={error} />
  if (!data) return <Loading />
  const { applications: a, interviews: i, jobs } = data

  return (
    <>
      <h1>Recruiter dashboard</h1>
      {aiMode === 'fake' && (
        <div className="alert alert-warning">
          <strong>Demo mode:</strong> no AI model is configured (AI_PROVIDER=fake). Screening results are simple
          placeholders. Set the Azure values in backend/.env for real AI screening.
        </div>
      )}

      <div className="stats">
        <Link to="/recruiter/applications?status=awaiting_review" className="stat highlight">
          <span>{a.by_status.awaiting_review}</span>Awaiting your review</Link>
        <Link to="/recruiter/applications" className="stat"><span>{a.total}</span>Applications</Link>
        <Link to="/recruiter/jobs" className="stat"><span>{jobs.open}</span>Open jobs</Link>
        <Link to="/recruiter/interviews" className="stat"><span>{i.upcoming_7_days}</span>Interviews next 7 days</Link>
      </div>

      <div className="grid">
        <div className="card">
          <h3>Screening</h3>
          <dl className="facts">
            <dt>Queued</dt><dd>{a.screening_queued}</dd>
            <dt>In progress</dt><dd>{a.screening_in_progress}</dd>
            <dt>AI screening failed</dt><dd>{a.screening_failed}</dd>
            <dt>Stalled (needs retry)</dt><dd className={a.screening_stalled ? 'danger' : ''}>{a.screening_stalled}</dd>
          </dl>
        </div>
        <div className="card">
          <h3>AI recommendation</h3>
          <dl className="facts">
            {['strong_direct_match', 'strong_potential', 'low_or_insufficient_evidence'].map((c) => (
              <Fragment key={c}><dt><Link to={`/recruiter/applications?category=${c}`}>{label(c)}</Link></dt><dd>{a.by_category[c] || 0}</dd></Fragment>
            ))}
          </dl>
          <p className="muted small">AI only suggests. Every application stays available for your decision.</p>
        </div>
        <div className="card">
          <h3>Interviews</h3>
          <dl className="facts">
            <dt>Waiting for candidate reply</dt><dd>{i.pending_responses}</dd>
            <dt><Link to="/recruiter/interviews?view=missed">Missed – action needed</Link></dt>
            <dd className={i.missed_awaiting_action ? 'danger' : ''}>{i.missed_awaiting_action}</dd>
            <dt>Outcome overdue</dt><dd className={i.outcome_overdue ? 'danger' : ''}>{i.outcome_overdue}</dd>
          </dl>
        </div>
        <div className="card">
          <h3>Applications by status</h3>
          <dl className="facts">
            {Object.entries(a.by_status).filter(([, n]) => n > 0).map(([s, n]) => (
              <Fragment key={s}><dt>{label(s)}</dt><dd>{n}</dd></Fragment>
            ))}
          </dl>
        </div>
      </div>
    </>
  )
}
