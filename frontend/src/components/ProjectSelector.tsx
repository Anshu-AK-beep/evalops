interface Props {
  projects: string[]
  selected: string
  onChange: (project: string) => void
}

export default function ProjectSelector({ projects, selected, onChange }: Props) {
  return (
    <select
      className="project-selector"
      value={selected}
      onChange={(e) => onChange(e.target.value)}
    >
      {projects.map((p) => (
        <option key={p} value={p}>
          {p}
        </option>
      ))}
    </select>
  )
}