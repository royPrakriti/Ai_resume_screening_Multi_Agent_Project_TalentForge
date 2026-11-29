import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Empty, ErrorMessage, Loading } from '../../components/Feedback.jsx'
import { api, query } from '../../services/api.js'
import { formatDate, label } from '../../services/format.js'

export default function BrowseJobs() {
  const [search, setSearch] = useState('')
  const [jobs, setJobs] = useState(null)
  const [error, setError] = useState(null)

  function load(term = search) {
    api(`/jobs${query({ search: term, page_size: 50 })}`)
      .then((r) => setJobs(r.items))
      .catch(setError)
  }

  useEffect(() => { load('') }, [])

  return (
    <>
      <div className="page-head">
        <h1>Open jobs</h1>
        <form className="search" onSubmit={(e) => { e.preventDefault(); load() }}>
          <input placeholder="Search title, description or location" value={search}
            onChange={(e) => setSearch(e.target.value)} />
          <button className="btn">Search</button>
        </form>
      </div>
      <ErrorMessage error={error} />
      {!jobs ? <Loading /> : jobs.length === 0 ? <Empty text="No open jobs match your search." /> : (
        <div className="grid">
          {jobs.map((job) => (
            <Link to={`/jobs/${job.id}`} key={job.id} className="card job-card">
              <h3>{job.title}</h3>
              <p className="muted">{job.location || 'Location flexible'} · {label(job.employment_type)} · {label(job.experience_level)}</p>
              <p className="clamp">{job.description}</p>
              <p className="muted small">Posted {formatDate(job.created_at)}</p>
            </Link>
          ))}
        </div>
      )}
    </>
  )
}
