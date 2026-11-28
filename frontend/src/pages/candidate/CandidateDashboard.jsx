import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ErrorMessage, Loading, Success } from '../../components/Feedback.jsx'
import { api } from '../../services/api.js'
import { formatDateTime } from '../../services/format.js'

const FIELDS = [
  ['full_name', 'Full name'], ['headline', 'Headline'], ['phone', 'Phone'], ['location', 'Location'],
  ['years_experience', 'Years of experience'], ['linkedin_url', 'LinkedIn URL'],
]

export default function CandidateDashboard() {
  const [profile, setProfile] = useState(null)
  const [stats, setStats] = useState(null)
  const [error, setError] = useState(null)
  const [saved, setSaved] = useState('')

  useEffect(() => {
    api('/candidates/me').then(setProfile).catch(setError)
    Promise.all([api('/applications/mine?page_size=100'), api('/interviews/mine?pending=true')])
      .then(([apps, interviews]) => setStats({ apps: apps.items, interviews }))
      .catch(setError)
  }, [])

  async function save(event) {
    event.preventDefault()
    setSaved('')
    setError(null)
    const body = {}
    for (const [key] of FIELDS) body[key] = profile[key] === '' ? null : profile[key]
    body.summary = profile.summary || null
    if (body.years_experience !== null) body.years_experience = Number(body.years_experience)
    try {
      setProfile(await api('/candidates/me', { method: 'PUT', body }))
      setSaved('Profile saved.')
    } catch (err) {
      setError(err)
    }
  }

  if (!profile || !stats) return error ? <ErrorMessage error={error} /> : <Loading />
  const invites = stats.interviews.filter((i) => i.can_respond)

  return (
    <>
      <h1>Welcome, {profile.full_name}</h1>
      <div className="stats">
        <Link to="/candidate/applications" className="stat"><span>{stats.apps.length}</span>Applications</Link>
        <Link to="/candidate/interviews" className="stat"><span>{stats.interviews.length}</span>Upcoming interviews</Link>
        <Link to="/candidate/interviews" className="stat highlight"><span>{invites.length}</span>Invitations to answer</Link>
      </div>

      {invites.length > 0 && (
        <div className="alert alert-info">
          You have {invites.length} interview invitation(s) waiting, next on {formatDateTime(invites[0].start_at)}.{' '}
          <Link to="/candidate/interviews">Respond now →</Link>
        </div>
      )}

      <div className="card">
        <h2>My profile</h2>
        <form className="form form-grid" onSubmit={save}>
          {FIELDS.map(([key, text]) => (
            <label key={key}>{text}
              <input type={key === 'years_experience' ? 'number' : 'text'} min="0" max="60"
                value={profile[key] ?? ''} onChange={(e) => setProfile({ ...profile, [key]: e.target.value })} />
            </label>
          ))}
          <label className="wide">Short summary
            <textarea rows="3" value={profile.summary ?? ''}
              onChange={(e) => setProfile({ ...profile, summary: e.target.value })} />
          </label>
          <div className="wide">
            <ErrorMessage error={error} />
            <Success text={saved} />
            <button className="btn">Save profile</button>
          </div>
        </form>
      </div>
    </>
  )
}
