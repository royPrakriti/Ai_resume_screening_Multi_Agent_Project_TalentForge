import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge, Empty, ErrorMessage, Loading } from '../../components/Feedback.jsx'
import { api, downloadFile } from '../../services/api.js'
import { formatDate } from '../../services/format.js'

const STAGE_HELP = {
  under_review: 'Your application is being reviewed.',
  interview_stage: 'You are in the interview stage. Check My interviews.',
  interview_completed: 'Your interview is complete. Thank you!',
  not_selected: 'The recruiter decided not to move forward this time.',
  closed: 'This application is closed.',
}

export default function MyApplications() {
  const [items, setItems] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    api('/applications/mine?page_size=100').then((r) => setItems(r.items)).catch(setError)
  }, [])

  return (
    <>
      <h1>My applications</h1>
      <ErrorMessage error={error} />
      {!items ? <Loading /> : items.length === 0 ? (
        <Empty text="You have not applied to any jobs yet." />
      ) : (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Job</th><th>Applied</th><th>Stage</th><th>What it means</th><th>Resume</th></tr></thead>
            <tbody>
              {items.map((a) => (
                <tr key={a.id}>
                  <td><Link to={`/jobs/${a.job.id}`}>{a.job.title}</Link></td>
                  <td>{formatDate(a.created_at)}</td>
                  <td><Badge value={a.stage} /></td>
                  <td className="muted">{STAGE_HELP[a.stage]}</td>
                  <td><button className="link" onClick={() => downloadFile(`/applications/${a.id}/resume`, a.resume_filename)}>
                    {a.resume_filename}</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
