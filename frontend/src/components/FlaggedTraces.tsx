import type { FlaggedTrace } from '../types'

interface Props {
  traces: FlaggedTrace[]
}

function truncate(text: string, max = 120): string {
  return text.length > max ? `${text.slice(0, max)}...` : text
}

export default function FlaggedTraces({ traces }: Props) {
  if (traces.length === 0) {
    return <p className="empty-state">No flagged traces -- nothing below threshold right now.</p>
  }

  return (
    <table className="flagged-table">
      <thead>
        <tr>
          <th>Time</th>
          <th>Model</th>
          <th>Prompt</th>
          <th>Low scores</th>
        </tr>
      </thead>
      <tbody>
        {traces.map((trace) => (
          <tr key={trace.id}>
            <td>{new Date(trace.created_at).toLocaleString()}</td>
            <td>{trace.model}</td>
            <td title={trace.prompt}>{truncate(trace.prompt)}</td>
            <td>
              {trace.scores
                .filter((s) => s.score < 0.7)
                .map((s) => (
                  <span key={s.dimension} className="flag-badge">
                    {s.dimension}: {s.score.toFixed(2)}
                  </span>
                ))}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}