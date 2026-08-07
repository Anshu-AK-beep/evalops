import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from 'recharts'
import type { TrendPoint } from '../types'

// Safety intentionally excluded -- it's a gate snapshot (see RadarChartView),
// not a trend, consistent with the backend's drift-detection design.
const DIMENSION_COLORS: Record<string, string> = {
  faithfulness: '#2563eb',
  hallucination: '#dc2626',
  relevance: '#16a34a',
  task_completion: '#ca8a04',
}

interface Props {
  data: TrendPoint[]
}

export default function TrendChart({ data }: Props) {
  if (data.length === 0) {
    return <p className="empty-state">No trend data yet for this project.</p>
  }

  return (
    <ResponsiveContainer width="100%" height={320}>
      <LineChart data={data}>
        <CartesianGrid strokeDasharray="3 3" />
        <XAxis dataKey="date" />
        <YAxis domain={[0, 1]} />
        <Tooltip />
        <Legend />
        {Object.keys(DIMENSION_COLORS).map((dim) => (
          <Line
            key={dim}
            type="monotone"
            dataKey={dim}
            stroke={DIMENSION_COLORS[dim]}
            connectNulls
            dot={false}
          />
        ))}
      </LineChart>
    </ResponsiveContainer>
  )
}