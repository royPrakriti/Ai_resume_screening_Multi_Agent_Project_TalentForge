// Small reusable pieces for loading, errors, empty lists and status badges.
import { label } from '../services/format.js'

export function Loading({ text = 'Loading…' }) {
  return <div className="loading">{text}</div>
}

export function ErrorMessage({ error }) {
  if (!error) return null
  const message = typeof error === 'string' ? error : error.message
  const fieldErrors = error?.details?.errors
  return (
    <div className="alert alert-error" role="alert">
      {message}
      {fieldErrors && (
        <ul>
          {fieldErrors.map((e) => <li key={e.field + e.message}>{e.field}: {e.message}</li>)}
        </ul>
      )}
    </div>
  )
}

export function Success({ text }) {
  return text ? <div className="alert alert-success">{text}</div> : null
}

export function Empty({ text }) {
  return <div className="empty">{text}</div>
}

const BADGE_COLORS = {
  // application / candidate stages
  submitted: 'grey', screening: 'blue', rescreen_requested: 'blue', awaiting_review: 'amber', on_hold: 'grey',
  not_proceeding: 'red', interviewing: 'blue', completed: 'green', closed: 'grey',
  under_review: 'amber', interview_stage: 'blue', interview_completed: 'green', not_selected: 'red',
  // interviews
  invited: 'amber', accepted: 'blue', declined: 'red', expired: 'red', no_show: 'red', cancelled: 'grey',
  rescheduled: 'grey',
  // AI
  strong_direct_match: 'green', strong_potential: 'blue', low_or_insufficient_evidence: 'grey',
  high: 'red', medium: 'amber', low: 'grey', succeeded: 'green', failed: 'red',
  met: 'green', partially_met: 'amber', not_met: 'red', unclear: 'grey',
  strong: 'green', moderate: 'blue', limited: 'amber',
  open: 'green',
}

export function Badge({ value, children }) {
  if (!value) return <span className="badge badge-grey">—</span>
  return <span className={`badge badge-${BADGE_COLORS[value] || 'grey'}`}>{children || label(value)}</span>
}
