import { useMemo, useState } from 'react'
import { Marker } from './Marker'
import { t } from './i18n'
import { domain, look, type Entity } from './model'

const SHOWN = 60

export function House({ entities, states, unit, selected, onSelect, touched }: {
  entities: Entity[]; states?: Map<string, string | null>; unit: (id: string) => string
  selected: string | null; onSelect: (id: string) => void; touched: Set<string>
}) {
  const [query, setQuery] = useState('')
  const [open, setOpen] = useState<Record<string, boolean>>({})
  // A real home has thousands of entities, and most are never looked at: update buttons, signal strength, LED modes.
  const [everything, setEverything] = useState(false)
  const spare = useMemo(() => entities.some((e) => e.used?.length) ? entities.filter((e) => e.kind === 'device' && !e.used?.length).length : 0, [entities])
  const few = spare > 0 && !everything && !query.trim()
  const rooms = useMemo(() => {
    const wanted = query.toLowerCase().split(/\s+/).filter(Boolean)
    const known = entities.some((e) => e.area)
    const found = new Map<string, Entity[]>()
    for (const e of entities) {
      if (e.kind === 'automation' || e.kind === 'script' || e.kind === 'scene') continue
      if (few && !e.used?.length && e.entity_id !== selected) continue
      // Entities HA makes for itself (sun, zones) are not the house.
      if (!wanted.length && ['sun', 'zone'].includes(domain(e.entity_id))) continue
      if (!wanted.length && e.entity_id.startsWith('sensor.sun_')) continue
      if (!wanted.every((w) => `${e.entity_id} ${e.name} ${e.area ?? ''}`.toLowerCase().includes(w))) continue
      const room = e.area ?? (e.kind === 'computed' ? t.computed : e.kind === 'helper' ? t.settings
        : known ? t.noRoom : t.kinds[domain(e.entity_id)] ?? t.others)
      found.set(room, [...(found.get(room) ?? []), e])
    }
    const last = [t.noRoom, t.settings, t.computed]
    return [...found].sort(([a], [b]) => last.indexOf(a) - last.indexOf(b) || a.localeCompare(b, undefined, { numeric: true }))
  }, [entities, query, few, selected, t])

  return (
    <section className="house" aria-label={t.house}>
      <input className="search" type="search" placeholder={t.find} aria-label={t.find}
        value={query} onChange={(e) => setQuery(e.target.value)} />
      {spare > 0 && (
        <label className="spare"><input type="checkbox" checked={!everything} onChange={(e) => setEverything(!e.target.checked)} /> {t.onlyUsed}
          {!everything && <span> {t.spare(spare)}</span>}</label>
      )}
      {rooms.length === 0 && <p className="hint">{t.notFound(query)}</p>}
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
                      <span className="state">{e.frozen && !states ? t.frozenState : ''}{now === 'lost' ? t.lost : `${state}${now === 'value' ? unit(e.entity_id) : ''}`}</span>
                    </button>
                  </li>
                )
              })}
            </ul>
            {shown.length < all.length && (
              <button type="button" className="quiet" onClick={() => setOpen({ ...open, [room]: true })}>{t.showAll(all.length)}</button>
            )}
          </div>
        )
      })}
    </section>
  )
}
