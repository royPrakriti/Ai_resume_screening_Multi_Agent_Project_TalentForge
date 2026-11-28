import { useState } from 'react'
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { ErrorMessage } from '../components/Feedback.jsx'
import { useAuth } from '../context/AuthContext.jsx'
import { homeFor } from '../routes/ProtectedRoute.jsx'

// One login for everyone. The ?as= value only changes the heading;
// the role saved in the database decides where the user goes after logging in.
export default function Login() {
  const { user, login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [params] = useSearchParams()
  const as = params.get('as')
  const [form, setForm] = useState({ email: '', password: '' })
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  if (user) return <Navigate to={homeFor(user)} replace />

  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const loggedIn = await login(form.email, form.password)
      navigate(location.state?.from || homeFor(loggedIn), { replace: true })
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  const title = as === 'recruiter' ? 'Recruiter login' : as === 'candidate' ? 'Candidate login' : 'Log in'

  return (
    <div className="auth-card card">
      <p className="welcome-brand">✦ TalentForge</p>
      <h1>{title}</h1>
      <form onSubmit={submit} className="form">
        <label>Email<input type="email" required value={form.email}
          onChange={(e) => setForm({ ...form, email: e.target.value })} /></label>
        <label>Password<input type="password" required value={form.password}
          onChange={(e) => setForm({ ...form, password: e.target.value })} /></label>
        <ErrorMessage error={error} />
        <button className="btn btn-block" disabled={busy}>{busy ? 'Logging in…' : 'Log in'}</button>
      </form>
      {as !== 'recruiter' && (
        <p className="muted">New candidate? <Link to="/register">Create an account</Link></p>
      )}
      {as === 'recruiter' && (
        <p className="muted small">Recruiter accounts are created by the administrator.</p>
      )}
      <p className="small"><Link to="/">← Back to start</Link></p>
    </div>
  )
}
