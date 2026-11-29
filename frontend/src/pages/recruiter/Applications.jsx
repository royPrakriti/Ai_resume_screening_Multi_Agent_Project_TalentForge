import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Badge, Empty, ErrorMessage, Loading } from '../../components/Feedback.jsx'
import { api, query } from '../../services/api.js'
import { formatDate, label } from '../../services/format.js'

const STATUSES = ['submitted', 'screening', 'rescreen_requested', 'awaiting_review', 'on_hold', 'not_proceeding',
  'interviewing', 'completed', 'closed']
const CATEGORIES = ['strong_direct_match', 'strong_potential', 'low_or_insufficient_evidence']

export default function Applications() {
  const [params, setParams] = useSearchParams()
  const [jobs, setJobs] = useState([])
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const page = Number(params.get('page') || 1)

  const filters = {
    job_id: params.get('job_id') || '', status: params.get('status') || '', category: params.get('category') || '',
    priority: params.get('priority') || '', search: params.get('search') || '', sort: params.get('sort') || 'priority',
  }

  useEffect(() => { api('/jobs?page_size=100').then((r) => setJobs(r.items)).catch(() => {}) }, [])

  useEffect(() => {
    const load = () => api(`/applications${query({ ...filters, page, page_size: 25 })}`).then(setData).catch(setError)
    load()
    const timer = setInterval(load, 10000) // keep screening progress up to date
    return () => clearInterval(timer)
  }, [params])

  const update = (key, value) => {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    if (key !== 'page') next.delete('page')
    setParams(next)
  }

  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1

  return (
    <>
      <h1>Applications</h1>
      <div className="filters card">
        <select value={filters.job_id} onChange={(e) => update('job_id', e.target.value)}>
          <option value="">All jobs</option>
          {jobs.map((j) => <option key={j.id} value={j.id}>{j.title}</option>)}
        </select>
        <select value={filters.status} onChange={(e) => update('status', e.target.value)}>
          <option value="">Any status</option>
          {STATUSES.map((s) => <option key={s} value={s}>{label(s)}</option>)}
        </select>
        <select value={filters.category} onChange={(e) => update('category', e.target.value)}>
          <option value="">Any AI category</option>
          {CATEGORIES.map((c) => <option key={c} value={c}>{label(c)}</option>)}
        </select>
        <select value={filters.priority} onChange={(e) => update('priority', e.target.value)}>
          <option value="">Any priority</option>
          {['high', 'medium', 'low'].map((p) => <option key={p} value={p}>{label(p)}</option>)}
        </select>
        <select value={filters.sort} onChange={(e) => update('sort', e.target.value)}>
          <option value="priority">Sort: priority</option>
          <option value="newest">Sort: newest</option>
          <option value="oldest">Sort: oldest</option>
        </select>
        <input placeholder="Search name or email" defaultValue={filters.search}
          onKeyDown={(e) => e.key === 'Enter' && update('search', e.target.value)} />
      </div>

      <ErrorMessage error={error} />
      {!data ? <Loading /> : data.items.length === 0 ? <Empty text="No applications match these filters." /> : (
        <>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Candidate</th><th>Job</th><th>Status</th><th>AI category</th><th>Priority</th>
                <th>Essentials</th><th>Applied</th></tr></thead>
              <tbody>
                {data.items.map((a) => (
                  <tr key={a.id}>
                    <td><Link to={`/recruiter/applications/${a.id}`}><strong>{a.candidate.full_name}</strong></Link>
                      <div className="muted small">{a.candidate.email}</div>
                      {a.tier1_employers?.length > 0 && (
                        <span className="badge badge-amber tier1" title="Tier-1 employer experience. Only used to order candidates with the same priority.">
                          Tier-1: {a.tier1_employers.join(', ')}</span>
                      )}</td>
                    <td>{a.job.title}</td>
                    <td><Badge value={a.status} /></td>
                    <td>{a.latest_screening_status === 'failed' ? <Badge value="failed">Screening failed</Badge> : <Badge value={a.category} />}</td>
                    <td><Badge value={a.priority} /></td>
                    <td>{a.essential_coverage || '—'}</td>
                    <td>{formatDate(a.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="pager">
            <button className="btn btn-small btn-ghost" disabled={page <= 1} onClick={() => update('page', page - 1)}>← Previous</button>
            <span>Page {page} of {pages} · {data.total} applications</span>
            <button className="btn btn-small btn-ghost" disabled={page >= pages} onClick={() => update('page', page + 1)}>Next →</button>
          </div>
        </>
      )}
    </>
  )
}
