import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../context/AuthContext.jsx'
import { homeFor } from '../routes/ProtectedRoute.jsx'
import { api } from '../services/api.js'
import { label } from '../services/format.js'

function UserIcon() {
  return (
    <svg viewBox="0 0 24 24" width="30" height="30" fill="none" stroke="currentColor" strokeWidth="1.8"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="12" cy="8" r="4" />
      <path d="M4 21c0-4 3.6-6.5 8-6.5s8 2.5 8 6.5" />
    </svg>
  )
}

function BriefcaseIcon() {
  return (
    <svg viewBox="0 0 24 24" width="30" height="30" fill="none" stroke="currentColor" strokeWidth="1.8"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="3" y="7" width="18" height="13" rx="2" />
      <path d="M9 7V5a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v2M3 13h18" />
    </svg>
  )
}

export default function LandingPage() {
  const { user } = useAuth()
  const [jobs, setJobs] = useState([])

  useEffect(() => {
    api('/jobs?page_size=3').then((r) => setJobs(r.items)).catch(() => {})
  }, [])

  // Logged-in users go straight to their own dashboard from either card
  const candidateLink = user ? homeFor(user) : '/login?as=candidate'
  const recruiterLink = user ? homeFor(user) : '/login?as=recruiter'

  return (
    <>
      <section className="welcome">
        <p className="welcome-brand">✦ TalentForge</p>
        <h1>Welcome to TalentForge</h1>
        <p className="welcome-tagline">AI-Powered Recruitment Screening Platform</p>
        <p className="welcome-text">
          Connecting talented candidates with opportunities and helping recruiters make smarter,
          fairer hiring decisions.
        </p>

        <div className="role-cards">
          <div className="role-card">
            <div className="role-icon"><UserIcon /></div>
            <h2>Candidate</h2>
            <p>Explore job opportunities, apply with your resume and track every step of your application.</p>
            <Link to={candidateLink} className="btn btn-block">
              {user?.role === 'candidate' ? 'Go to my dashboard →' : 'Continue as Candidate →'}
            </Link>
          </div>

          <div className="role-card">
            <div className="role-icon"><BriefcaseIcon /></div>
            <h2>Recruiter</h2>
            <p>Manage job openings, review AI-screened applications and schedule interviews in one place.</p>
            <Link to={recruiterLink} className="btn btn-block">
              {user?.role === 'recruiter' ? 'Go to my dashboard →' : 'Continue as Recruiter →'}
            </Link>
          </div>
        </div>
      </section>

      <section className="features">
        <div className="card feature"><span className="feature-dot" /><h3>Evidence-based screening</h3>
          <p className="muted">Every finding links to text from the resume. Missing information is marked unclear, never counted against you.</p></div>
        <div className="card feature"><span className="feature-dot" /><h3>Fair by design</h3>
          <p className="muted">Practical experience and transferable skills count. Company prestige does not. No one is rejected by AI.</p></div>
        <div className="card feature"><span className="feature-dot" /><h3>Clear interview steps</h3>
          <p className="muted">Accept or decline invitations in one click and see every update in your notifications.</p></div>
      </section>

      {jobs.length > 0 && (
        <section>
          <div className="section-head"><h2>Latest openings</h2><Link to="/jobs">See all jobs →</Link></div>
          <div className="grid">
            {jobs.map((job) => (
              <Link to={`/jobs/${job.id}`} key={job.id} className="card job-card">
                <h3>{job.title}</h3>
                <p className="muted">{job.location || 'Location flexible'} · {label(job.employment_type)} · {label(job.experience_level)}</p>
              </Link>
            ))}
          </div>
        </section>
      )}
    </>
  )
}
