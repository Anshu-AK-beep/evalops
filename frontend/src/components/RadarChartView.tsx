import {
  Radar,
  RadarChart,
  PolarGrid,
  PolarAngleAxis,
  PolarRadiusAxis,
  ResponsiveContainer,
} from 'recharts'
import type { RadarData } from '../types'

const DIMENSION_LABELS: Record<string, string> = {
  faithfulness: 'Faithfulness',
  hallucination: 'Hallucination',
  relevance: 'Relevance',
  task_completion: 'Task Completion',
  safety: 'Safety',
}

interface Props {
  data: RadarData | null
}

export default function RadarChartView({ data }: Props) {
  if (!data) {
    return <p className="empty-state">No radar data yet for this project.</p>
  }

  // Dimensions with zero data plot as 0 on the chart (Recharts needs a
  // number), but hasData distinguishes "truly zero" from "no data yet" --
  // not currently rendered differently, flagged here as a known limitation
  // rather than silently misleading.
  const chartData = Object.entries(data.scores).map(([dimension, score]) => ({
    dimension: DIMENSION_LABELS[dimension] ?? dimension,
    score: score ?? 0,
    hasData: score !== null,
  }))

  return (
    <ResponsiveContainer width="100%" height={320}>
      <RadarChart data={chartData}>
        <PolarGrid />
        <PolarAngleAxis dataKey="dimension" />
        <PolarRadiusAxis domain={[0, 1]} />
        <Radar name="Average score" dataKey="score" stroke="#2563eb" fill="#2563eb" fillOpacity={0.35} />
      </RadarChart>
    </ResponsiveContainer>
  )
}