import { useEffect, useState } from 'react'
import ProjectSelector from './components/ProjectSelector'
import TrendChart from './components/TrendChart'
import RadarChartView from './components/RadarChartView'
import FlaggedTraces from './components/FlaggedTraces'
import ModelComparison from './components/ModelComparison'
import { fetchProjects, fetchTrend, fetchRadar, fetchFlagged, fetchModelComparison } from './api'
import type { TrendPoint, RadarData, FlaggedTrace, ModelComparisonRow } from './types'

export default function App() {
  const [projects, setProjects] = useState<string[]>([])
  const [selectedProject, setSelectedProject] = useState<string>('')
  const [trend, setTrend] = useState<TrendPoint[]>([])
  const [radar, setRadar] = useState<RadarData | null>(null)
  const [flagged, setFlagged] = useState<FlaggedTrace[]>([])
  const [comparison, setComparison] = useState<ModelComparisonRow[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    fetchProjects()
      .then((list) => {
        setProjects(list)
        if (list.length > 0) setSelectedProject(list[0])
      })
      .catch((err: Error) => setError(err.message))
  }, [])

  useEffect(() => {
    if (!selectedProject) return

    setLoading(true)
    setError(null)

    Promise.all([
      fetchTrend(selectedProject),
      fetchRadar(selectedProject),
      fetchFlagged(selectedProject),
      fetchModelComparison(selectedProject),
    ])
      .then(([trendData, radarData, flaggedData, comparisonData]) => {
        setTrend(trendData)
        setRadar(radarData)
        setFlagged(flaggedData)
        setComparison(comparisonData)
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false))
  }, [selectedProject])

  return (
    <div className="dashboard">
      <header>
        <h1>EvalOps Dashboard</h1>
        {projects.length > 0 && (
          <ProjectSelector projects={projects} selected={selectedProject} onChange={setSelectedProject} />
        )}
      </header>

      {error && <div className="error-banner">Error: {error}</div>}
      {loading && <div className="loading-banner">Loading...</div>}

      {!loading && selectedProject && (
        <div className="dashboard-grid">
          <section>
            <h2>Quality Trend (30 days)</h2>
            <TrendChart data={trend} />
          </section>

          <section>
            <h2>Current Snapshot (all dimensions)</h2>
            <RadarChartView data={radar} />
          </section>

          <section className="full-width">
            <h2>Model Comparison</h2>
            <ModelComparison data={comparison} />
          </section>

          <section className="full-width">
            <h2>Flagged Traces (score &lt; 0.7)</h2>
            <FlaggedTraces traces={flagged} />
          </section>
        </div>
      )}

      {!loading && projects.length === 0 && (
        <p className="empty-state">
          No projects found yet -- instrument an app with the SDK and submit a trace to get started.
        </p>
      )}
    </div>
  )
}