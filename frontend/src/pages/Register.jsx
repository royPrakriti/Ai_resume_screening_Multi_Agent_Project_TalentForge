import { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { ErrorMessage } from '../components/Feedback.jsx'
import { useAuth } from '../context/AuthContext.jsx'
import { homeFor } from '../routes/ProtectedRoute.jsx'

export default function Register() {
  const { user, register } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState({ fullName: '', email: '', password: '' })
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  if (user) return <Navigate to={homeFor(user)} replace />

  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await register(form.fullName, form.email, form.password)
      navigate('/candidate', { replace: true })
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="auth-card card">
      <p className="welcome-brand">✦ TalentForge</p>
      <h1>Create a candidate account</h1>
      <form onSubmit={submit} className="form">
        <label>Full name<input required value={form.fullName}
          onChange={(e) => setForm({ ...form, fullName: e.target.value })} /></label>
        <label>Email<input type="email" required value={form.email}
          onChange={(e) => setForm({ ...form, email: e.target.value })} /></label>
        <label>Password <span className="muted">(at least 8 characters)</span>
          <input type="password" required minLength={8} value={form.password}
            onChange={(e) => setForm({ ...form, password: e.target.value })} /></label>
        <ErrorMessage error={error} />
        <button className="btn btn-block" disabled={busy}>{busy ? 'Creating…' : 'Create account'}</button>
      </form>
      <p className="muted">Already registered? <Link to="/login?as=candidate">Log in</Link></p>
      <p className="small"><Link to="/">← Back to start</Link></p>
    </div>
  )
}
