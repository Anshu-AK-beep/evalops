export interface TrendPoint {
  date: string
  faithfulness?: number
  hallucination?: number
  relevance?: number
  task_completion?: number
}

export interface RadarData {
  scores: Record<string, number | null>
  sample_sizes: Record<string, number>
}

export interface FlaggedScore {
  dimension: string
  score: number
}

export interface FlaggedTrace {
  id: string
  created_at: string
  prompt: string
  response: string
  model: string
  scores: FlaggedScore[]
}

export interface ModelComparisonRow {
  model: string
  faithfulness?: number
  hallucination?: number
  relevance?: number
  task_completion?: number
  safety?: number
}