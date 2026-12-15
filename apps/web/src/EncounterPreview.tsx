import { useState } from 'react'

type Encounter = {
  id: string
  occurredAt: string
  specialty: string | null
  practitioner: string | null
}

const examples: Encounter[] = [
  { id: 'demo-02', occurredAt: '2026-11-18T10:00:00-03:00', specialty: 'Medicina general', practitioner: 'Profesional ficticio' },
  { id: 'demo-01', occurredAt: '2026-10-06T09:30:00-03:00', specialty: null, practitioner: null },
]

const dateFormatter = new Intl.DateTimeFormat('es-CL', {
  dateStyle: 'medium',
  timeZone: 'America/Santiago',
})

export function EncounterPreview() {
  const [specialty, setSpecialty] = useState('')
  const visible = examples.filter(item => !specialty || item.specialty === specialty)
  const specialties = [...new Set(examples.flatMap(item => item.specialty ? [item.specialty] : []))]

  return (
    <section aria-labelledby="encounters-title">
      <h2 id="encounters-title">Cronología de encuentros</h2>
      <p><strong>Demostración con datos ficticios · Expediente de ejemplo</strong></p>
      <label htmlFor="demo-specialty">Especialidad </label>
      <select id="demo-specialty" value={specialty} onChange={event => setSpecialty(event.target.value)}>
        <option value="">Todas</option>
        {specialties.map(value => <option key={value}>{value}</option>)}
      </select>
      <p role="status">{visible.length === 1 ? '1 encuentro' : `${visible.length} encuentros`}</p>
      <ol className="encounter-list">
        {visible.map(item => (
          <li key={item.id}>
            <time dateTime={item.occurredAt}>{dateFormatter.format(new Date(item.occurredAt))}</time>
            <h3>{item.specialty ?? 'Especialidad sin registro'}</h3>
            <p>Profesional: {item.practitioner ?? 'Sin registro'}</p>
            <p>Procedencia: ejemplo ficticio</p>
          </li>
        ))}
      </ol>
    </section>
  )
}
