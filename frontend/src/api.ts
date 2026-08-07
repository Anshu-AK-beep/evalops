import type { TrendPoint, RadarData, FlaggedTrace, ModelComparisonRow } from './types'

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000'

async function get<T>(path: string, params: Record<string, string | number> = {}): Promise<T> {
  const url = new URL(`${API_BASE}${path}`)
  Object.entries(params).forEach(([key, value]) => url.searchParams.set(key, String(value)))

  const response = await fetch(url.toString())
  if (!response.ok) {
    throw new Error(`API error ${response.status}: ${await response.text()}`)
  }
  return response.json() as Promise<T>
}

export function fetchTrend(project: string, days = 30): Promise<TrendPoint[]> {
  return get<TrendPoint[]>('/analytics/trend', { project, days })
}

export function fetchRadar(project: string, days = 30): Promise<RadarData> {
  return get<RadarData>('/analytics/radar', { project, days })
}

export function fetchFlagged(project: string, threshold = 0.7): Promise<FlaggedTrace[]> {
  return get<FlaggedTrace[]>('/analytics/flagged', { project, threshold })
}

export function fetchModelComparison(project: string, days = 30): Promise<ModelComparisonRow[]> {
  return get<ModelComparisonRow[]>('/analytics/compare', { project, days })
}

// No dedicated "list distinct projects" endpoint exists yet -- derived from
// /traces as a pragmatic stopgap for this step. A real /projects endpoint
// would be a reasonable small addition later; skipped now to keep this step
// scoped to the four analytics views the briefing actually calls for.
export async function fetchProjects(): Promise<string[]> {
  const traces = await get<Array<{ project: string }>>('/traces', { limit: 200 })
  return Array.from(new Set(traces.map((t) => t.project)))
}