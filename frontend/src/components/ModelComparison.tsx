import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from 'recharts'
import type { ModelComparisonRow } from '../types'

const DIMENSION_COLORS: Record<string, string> = {
  faithfulness: '#2563eb',
  hallucination: '#dc2626',
  relevance: '#16a34a',
  task_completion: '#ca8a04',
  safety: '#7c3aed',
}

interface Props {
  data: ModelComparisonRow[]
}

export default function ModelComparison({ data }: Props) {
  if (data.length === 0) {
    return <p className="empty-state">No data yet to compare models.</p>
  }

  return (
    <ResponsiveContainer width="100%" height={320}>
      <BarChart data={data}>
        <CartesianGrid strokeDasharray="3 3" />
        <XAxis dataKey="model" />
        <YAxis domain={[0, 1]} />
        <Tooltip />
        <Legend />
        {Object.keys(DIMENSION_COLORS).map((dim) => (
          <Bar key={dim} dataKey={dim} fill={DIMENSION_COLORS[dim]} />
        ))}
      </BarChart>
    </ResponsiveContainer>
  )
}