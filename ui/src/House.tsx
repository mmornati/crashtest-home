import { useMemo, useState } from 'react'
import { Marker } from './Marker'
import { domain, look, type Entity } from './model'

const SHOWN = 60
const KINDS: Record<string, string> = {
  sensor: 'Sensors', binary_sensor: 'Detectors', switch: 'Switches', light: 'Lights', cover: 'Covers', climate: 'Climate',
  person: 'People', calendar: 'Calendars', input_boolean: 'Settings', input_number: 'Settings', input_select: 'Settings',
  input_datetime: 'Settings', input_text: 'Settings', number: 'Device settings', select: 'Device settings',
}

export function House({ entities, states, unit, selected, onSelect, touched }: {
  entities: Entity[]; states?: Map<string, string | null>; unit: (id: string) => string
  selected: string | null; onSelect: (id: string) => void; touched: Set<string>
}) {
  const [query, setQuery] = useState('')
  const [open, setOpen] = useState<Record<string, boolean>>({})
  const rooms = useMemo(() => {
    const wanted = query.toLowerCase().split(/\s+/).filter(Boolean)
    const known = entities.some((e) => e.area)
    const found = new Map<string, Entity[]>()
    for (const e of entities) {
      if (e.kind === 'automation' || e.kind === 'script' || e.kind === 'scene') continue
      // Entities HA makes for itself (sun, zones) are not the house.
      if (!wanted.length && ['sun', 'zone'].includes(domain(e.entity_id))) continue
      if (!wanted.length && e.entity_id.startsWith('sensor.sun_')) continue
      if (!wanted.every((w) => `${e.entity_id} ${e.name} ${e.area ?? ''}`.toLowerCase().includes(w))) continue
      const room = e.area ?? (e.kind === 'computed' ? 'Worked out by your config' : e.kind === 'helper' ? 'Settings'
        : known ? 'No room' : KINDS[domain(e.entity_id)] ?? 'Others')
      found.set(room, [...(found.get(room) ?? []), e])
    }
    const last = ['No room', 'Settings', 'Worked out by your config']
    return [...found].sort(([a], [b]) => last.indexOf(a) - last.indexOf(b) || a.localeCompare(b, undefined, { numeric: true }))
  }, [entities, query])

  return (
    <section className="house" aria-label="House">
      <input className="search" type="search" placeholder="Find a device" aria-label="Find a device"
        value={query} onChange={(e) => setQuery(e.target.value)} />
      {rooms.length === 0 && <p className="hint">Nothing here is called “{query}”. Try part of its id, such as sensor.</p>}
      {rooms.map(([room, all]) => {
        const shown = open[room] || query ? all : all.slice(0, SHOWN)
        return (
          <div className="room" key={room}>
            <h2>{room}</h2>
            <ul>
              {shown.map((e) => {
                const state = states ? states.get(e.entity_id) : e.state
                const now = look(state)
                return (
                  <li key={e.entity_id}>
                    <button type="button" title={e.entity_id} aria-pressed={selected === e.entity_id}
                      className={`device ${now}${touched.has(e.entity_id) ? ' touched' : ''}`} onClick={() => onSelect(e.entity_id)}>
                      <Marker look={now} />
                      <span className="name">{e.name}</span>
                      <span className="state">{now === 'lost' ? 'lost' : `${state}${now === 'value' ? unit(e.entity_id) : ''}`}</span>
                    </button>
                  </li>
                )
              })}
            </ul>
            {shown.length < all.length && (
              <button type="button" className="quiet" onClick={() => setOpen({ ...open, [room]: true })}>Show all {all.length}</button>
            )}
          </div>
        )
      })}
    </section>
  )
}
