import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ErrorMessage, Loading, Success } from '../../components/Feedback.jsx'
import { useAuth } from '../../context/AuthContext.jsx'
import { api } from '../../services/api.js'
import { label } from '../../services/format.js'

const MAX_MB = 15

export default function JobDetails() {
  const { jobId } = useParams()
  const { user } = useAuth()
  const [job, setJob] = useState(null)
  const [error, setError] = useState(null)
  const [file, setFile] = useState(null)
  const [busy, setBusy] = useState(false)
  const [applyError, setApplyError] = useState(null)
  const [applied, setApplied] = useState(false)

  useEffect(() => {
    api(`/jobs/${jobId}`).then(setJob).catch(setError)
  }, [jobId])

  async function submit(event) {
    event.preventDefault()
    setApplyError(null)
    // Quick checks in the browser (the backend checks again, including the real file content)
    if (!file) return setApplyError('Please choose your resume.')
    if (!/\.(pdf|docx)$/i.test(file.name)) return setApplyError('Only PDF or DOCX files are accepted.')
    if (file.size > MAX_MB * 1024 * 1024) return setApplyError(`The file must be ${MAX_MB} MB or smaller.`)

    const form = new FormData()
    form.append('job_id', jobId)
    form.append('resume', file)
    setBusy(true)
    try {
      await api('/applications', { method: 'POST', form })
      setApplied(true)
      window.dispatchEvent(new Event('notifications:changed'))
    } catch (err) {
      setApplyError(err)
    } finally {
      setBusy(false)
    }
  }

  if (error) return <ErrorMessage error={error} />
  if (!job) return <Loading />

  return (
    <div className="two-col">
      <article className="card">
        <Link to="/jobs" className="muted small">← All jobs</Link>
        <h1>{job.title}</h1>
        <p className="muted">{job.location || 'Location flexible'} · {label(job.employment_type)} · {label(job.experience_level)}</p>
        <p className="pre">{job.description}</p>
        <h3>Requirements</h3>
        <ul className="requirements">
          {job.requirements.map((r) => (
            <li key={r.id}>{r.text} {r.is_essential ? <span className="badge badge-blue">Essential</span>
              : <span className="badge badge-grey">Nice to have</span>}</li>
          ))}
        </ul>
      </article>

      <aside className="card">
        <h2>Apply</h2>
        {!user && <p>Please <Link to="/login" state={{ from: `/jobs/${jobId}` }}>log in</Link> or{' '}
          <Link to="/register">create an account</Link> to apply.</p>}
        {user?.role === 'recruiter' && <p className="muted">You are logged in as the recruiter.</p>}
        {user?.role === 'candidate' && (applied ? (
          <>
            <Success text="Application sent! We are reviewing your resume." />
            <Link to="/candidate/applications" className="btn">See my applications</Link>
          </>
        ) : (
          <form onSubmit={submit} className="form">
            <label>Resume (PDF or DOCX, max {MAX_MB} MB)
              <input type="file" accept=".pdf,.docx" onChange={(e) => setFile(e.target.files[0])} />
            </label>
            <ErrorMessage error={applyError} />
            <button className="btn" disabled={busy}>{busy ? 'Uploading…' : 'Submit application'}</button>
            <p className="muted small">Your resume is only visible to the recruiter.</p>
          </form>
        ))}
      </aside>
    </div>
  )
}
