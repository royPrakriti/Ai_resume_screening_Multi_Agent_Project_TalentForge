import { Badge } from './Feedback.jsx'
import { formatDateTime, label } from '../services/format.js'

function Quotes({ items }) {
  if (!items?.length) return <span className="muted small">No direct quote</span>
  return items.map((q) => <blockquote key={q}>“{q}”</blockquote>)
}

// Agent 2A output: category, priority, dimensions and explanation
export function RecommendationView({ run }) {
  if (run.status === 'failed') return null
  const rec = run.recommendation
  if (!rec) {
    return (
      <div className="card">
        <h2>AI recommendation</h2>
        <p className="muted">{run.recommendation_error ? `Not available: ${run.recommendation_error}` : 'Being prepared…'}</p>
      </div>
    )
  }
  return (
    <div className="card">
      <div className="row-between">
        <h2>AI recommendation</h2>
        <div className="row"><Badge value={rec.category} /><Badge value={rec.priority}>Priority: {label(rec.priority)}</Badge></div>
      </div>
      <p>{rec.explanation}</p>
      {rec.tier1_employers?.length > 0 && (
        <div className="alert alert-warning small">
          <strong>Tier-1 employer experience:</strong> {rec.tier1_employers.join(', ')}. This only moves the candidate
          ahead of others with the same priority in the list. It does not change the category, priority or findings.
        </div>
      )}
      {rec.consistency_adjustments?.length > 0 && (
        <div className="alert alert-info small">{rec.consistency_adjustments.join(' ')}</div>
      )}
      <div className="dimensions">
        {Object.entries(rec.dimensions).map(([name, d]) => (
          <div key={name} className="dimension">
            <div className="row-between"><strong>{label(name)}</strong><Badge value={d.rating} /></div>
            <p className="small muted">{d.reason}</p>
          </div>
        ))}
      </div>
      {rec.points_to_verify_in_interview?.length > 0 && (
        <><h3>Verify in the interview</h3><ul>{rec.points_to_verify_in_interview.map((p) => <li key={p}>{p}</li>)}</ul></>
      )}
      <p className="muted small">The AI only recommends. You make the decision. Confidence: {label(rec.confidence)}.</p>
    </div>
  )
}

// Agent 1 output: the screening report with evidence
export function ReportView({ run }) {
  if (run.status === 'failed') {
    return (
      <div className="card">
        <h2>Screening report</h2>
        <div className="alert alert-error">AI screening failed: {run.error_message}. Review the resume manually or use Re-screen.</div>
      </div>
    )
  }
  const r = run.report
  return (
    <div className="card">
      <div className="row-between">
        <h2>Screening report <span className="muted small">run #{run.run_number}</span></h2>
        <span className="muted small">{run.model_name} · {formatDateTime(run.created_at)}</span>
      </div>
      <p>{r.summary}</p>
      <p className="muted small">
        Essentials met: {r.coverage.essential_met}/{r.coverage.essential_total} · partly: {r.coverage.essential_partially_met} ·
        unclear: {r.coverage.essential_unclear} · Evidence: {r.grounding.verified_quotes} verified quotes
        {r.grounding.removed_quotes > 0 && `, ${r.grounding.removed_quotes} unverifiable quotes removed`}
      </p>

      <h3>Requirement findings</h3>
      <div className="table-wrap">
        <table>
          <thead><tr><th>Requirement</th><th>Finding</th><th>Evidence from the resume</th></tr></thead>
          <tbody>
            {r.requirement_findings.map((f) => (
              <tr key={f.requirement_id}>
                <td><strong>{f.requirement_id}</strong> {f.requirement}
                  {f.is_essential && <div><span className="badge badge-blue">Essential</span></div>}</td>
                <td><Badge value={f.status} /><p className="small muted">{f.reasoning}</p></td>
                <td><Quotes items={f.evidence} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="grid">
        <div><h3>Strengths</h3><ul>{r.strengths.map((s) => <li key={s}>{s}</li>)}</ul></div>
        <div><h3>Potential concerns</h3><ul>{r.concerns.map((s) => <li key={s}>{s}</li>)}</ul></div>
      </div>

      {r.relevant_experience.length > 0 && (<><h3>Relevant experience</h3>
        {r.relevant_experience.map((e) => (
          <div key={e.role + e.organization} className="item"><strong>{e.role}</strong>{e.organization && ` · ${e.organization}`}
            {e.duration_text && <span className="muted"> · {e.duration_text}</span>}<p className="small">{e.relevance}</p><Quotes items={e.evidence} /></div>
        ))}</>)}

      {r.projects.length > 0 && (<><h3>Projects</h3>
        {r.projects.map((p) => (
          <div key={p.name} className="item"><strong>{p.name}</strong> <Badge value={p.relevance} />
            <p className="small">{p.description}</p><p className="muted small">{p.technologies.join(', ')}</p><Quotes items={p.evidence} /></div>
        ))}</>)}

      {r.relevant_skills.length > 0 && (<><h3>Relevant skills</h3>
        <div className="chips">{r.relevant_skills.map((s) => <span key={s.skill} className="chip" title={s.evidence.join(' | ')}>{s.skill}</span>)}</div></>)}

      {r.transferable_skills.length > 0 && (<><h3>Transferable skills</h3>
        <ul>{r.transferable_skills.map((t) => <li key={t.skill}><strong>{t.skill}:</strong> {t.how_it_transfers}</li>)}</ul></>)}

      {r.achievements.length > 0 && (<><h3>Achievements</h3><ul>{r.achievements.map((a) => <li key={a.text}>{a.text}</li>)}</ul></>)}

      <h3>Confidence and uncertainty</h3>
      <p><Badge value={r.confidence}>Confidence: {label(r.confidence)}</Badge></p>
      <ul>{r.uncertainty_notes.map((n) => <li key={n} className="muted">{n}</li>)}</ul>
      <h3>Overall assessment</h3>
      <p>{r.overall_assessment}</p>
    </div>
  )
}
