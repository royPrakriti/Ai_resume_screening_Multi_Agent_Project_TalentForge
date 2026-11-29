import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge, Empty, ErrorMessage, Loading, Success } from '../../components/Feedback.jsx'
import { api } from '../../services/api.js'
import { formatDate, label } from '../../services/format.js'

const EMPTY_JOB = {
  title: '', description: '', location: '', employment_type: 'full_time', experience_level: 'mid',
  requirements: [{ text: '', is_essential: true }],
}

export default function ManageJobs() {
  const [jobs, setJobs] = useState(null)
  const [editing, setEditing] = useState(null) // null = list view; {id?, ...fields} = form
  const [error, setError] = useState(null)
  const [message, setMessage] = useState('')

  const load = () => api('/jobs?page_size=100').then((r) => setJobs(r.items)).catch(setError)
  useEffect(() => { load() }, [])

  async function save(event) {
    event.preventDefault()
    setError(null)
    const body = {
      title: editing.title, description: editing.description, location: editing.location || null,
      employment_type: editing.employment_type, experience_level: editing.experience_level,
      requirements: editing.requirements.filter((r) => r.text.trim()),
    }
    try {
      if (editing.id) await api(`/jobs/${editing.id}`, { method: 'PATCH', body })
      else await api('/jobs', { method: 'POST', body })
      setMessage(editing.id ? 'Job updated.' : 'Job published.')
      setEditing(null)
      load()
    } catch (err) {
      setError(err)
    }
  }

  async function closeJob(job) {
    if (!window.confirm(`Close "${job.title}"? Candidates can no longer apply. Existing applications stay.`)) return
    try {
      await api(`/jobs/${job.id}/close`, { method: 'POST' })
      setMessage('Job closed.')
      load()
    } catch (err) {
      setError(err)
    }
  }

  const setReq = (index, change) => setEditing({
    ...editing, requirements: editing.requirements.map((r, i) => (i === index ? { ...r, ...change } : r)),
  })

  if (editing) {
    return (
      <div className="card">
        <h1>{editing.id ? 'Edit job' : 'New job'}</h1>
        <form className="form" onSubmit={save}>
          <label>Title<input required value={editing.title} onChange={(e) => setEditing({ ...editing, title: e.target.value })} /></label>
          <label>Description<textarea required rows="6" value={editing.description}
            onChange={(e) => setEditing({ ...editing, description: e.target.value })} /></label>
          <div className="form-grid">
            <label>Location<input value={editing.location || ''} onChange={(e) => setEditing({ ...editing, location: e.target.value })} /></label>
            <label>Employment type<select value={editing.employment_type} onChange={(e) => setEditing({ ...editing, employment_type: e.target.value })}>
              {['full_time', 'part_time', 'contract', 'internship'].map((v) => <option key={v} value={v}>{label(v)}</option>)}
            </select></label>
            <label>Experience level<select value={editing.experience_level} onChange={(e) => setEditing({ ...editing, experience_level: e.target.value })}>
              {['entry', 'mid', 'senior'].map((v) => <option key={v} value={v}>{label(v)}</option>)}
            </select></label>
          </div>
          <fieldset>
            <legend>Requirements (at least one essential)</legend>
            {editing.requirements.map((r, index) => (
              <div className="req-row" key={index}>
                <input placeholder="e.g. 3+ years building REST APIs" value={r.text} onChange={(e) => setReq(index, { text: e.target.value })} />
                <label className="check"><input type="checkbox" checked={r.is_essential}
                  onChange={(e) => setReq(index, { is_essential: e.target.checked })} /> Essential</label>
                <button type="button" className="btn btn-small btn-ghost" disabled={editing.requirements.length === 1}
                  onClick={() => setEditing({ ...editing, requirements: editing.requirements.filter((_, i) => i !== index) })}>Remove</button>
              </div>
            ))}
            <button type="button" className="btn btn-small btn-ghost"
              onClick={() => setEditing({ ...editing, requirements: [...editing.requirements, { text: '', is_essential: false }] })}>
              + Add requirement</button>
          </fieldset>
          <ErrorMessage error={error} />
          <div className="row">
            <button className="btn">{editing.id ? 'Save changes' : 'Publish job'}</button>
            <button type="button" className="btn btn-ghost" onClick={() => { setEditing(null); setError(null) }}>Cancel</button>
          </div>
          {editing.id && <p className="muted small">Earlier screening reports keep the requirements they were based on.</p>}
        </form>
      </div>
    )
  }

  return (
    <>
      <div className="page-head">
        <h1>Jobs</h1>
        <button className="btn" onClick={() => { setMessage(''); setEditing({ ...EMPTY_JOB }) }}>+ New job</button>
      </div>
      <Success text={message} />
      <ErrorMessage error={error} />
      {!jobs ? <Loading /> : jobs.length === 0 ? <Empty text="No jobs yet. Create your first job." /> : (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Title</th><th>Status</th><th>Applications</th><th>Created</th><th></th></tr></thead>
            <tbody>
              {jobs.map((job) => (
                <tr key={job.id}>
                  <td><strong>{job.title}</strong><div className="muted small">{job.location} · {label(job.experience_level)}</div></td>
                  <td><Badge value={job.status} /></td>
                  <td><Link to={`/recruiter/applications?job_id=${job.id}`}>{job.application_count}</Link></td>
                  <td>{formatDate(job.created_at)}</td>
                  <td className="actions">
                    <button className="btn btn-small btn-ghost" onClick={() => { setMessage(''); setEditing(job) }}>Edit</button>
                    {job.status === 'open' && <button className="btn btn-small btn-danger" onClick={() => closeJob(job)}>Close</button>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
