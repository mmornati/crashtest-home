import { useEffect, useState } from 'react'
import { Marker } from './Marker'
import { domain, look, LOST, typed, type Entity } from './model'

// What a device can be, for the ones that have few states.
const CHOICES: Record<string, string[]> = {
  switch: ['on', 'off'], binary_sensor: ['on', 'off'], light: ['on', 'off'], input_boolean: ['on', 'off'], fan: ['on', 'off'],
  cover: ['open', 'closed'], valve: ['open', 'closed'], lock: ['locked', 'unlocked'], person: ['home', 'not_home'],
  device_tracker: ['home', 'not_home'], vacuum: ['cleaning', 'docked'],
}

export function Bench({ entity, unit, busy, act, onCheck }: {
  entity: Entity; unit: string; busy: boolean
  act: (verb: string, arg?: unknown) => void; onCheck: (id: string, state: string) => void
}) {
  const [text, setText] = useState('')
  const id = entity.entity_id, state = entity.state ?? LOST, lost = state === LOST
  const options = entity.attributes?.options ?? entity.attributes?.hvac_modes
  const choices = CHOICES[domain(id)] ?? (Array.isArray(options) ? options.map(String) : null)
  const numeric = !choices && !Number.isNaN(Number(state))
  const [wanted, setWanted] = useState(state)
  useEffect(() => setWanted(state), [id, state])
  useEffect(() => setText(lost ? '' : state), [id, state, lost])
  const set = (value: string | number) => act('set', { [id]: value })

  return (
    <section className="bench" aria-label={entity.name}>
      <header>
        <Marker look={look(state)} size={44} />
        <div><h2>{entity.name}</h2><code>{id}</code>{entity.frozen && <p className="hint">Frozen: it keeps saying {state}, whatever happens.</p>}</div>
        <strong>{lost ? 'lost' : `${state}${look(state) === 'value' ? unit : ''}`}</strong>
      </header>
      {entity.kind === 'computed' ? (
        <p className="hint">Your config works this one out. Change the devices it reads.</p>
      ) : (
        <div className="controls">
          {!lost && choices && choices.map((c) => (
            <button type="button" key={c} disabled={busy || c === state} onClick={() => set(c)}>Set {c.replaceAll('_', ' ')}</button>
          ))}
          {!lost && !choices && (
            <form onSubmit={(e) => { e.preventDefault(); set(typed(text)) }}>
              {numeric && <button type="button" disabled={busy} aria-label="Less" onClick={() => set(step(state, -1))}>−</button>}
              <input value={text} aria-label={`New value of ${entity.name}`} inputMode={numeric ? 'decimal' : 'text'}
                onChange={(e) => setText(e.target.value)} />
              {numeric && <button type="button" disabled={busy} aria-label="More" onClick={() => set(step(state, 1))}>+</button>}
              <button type="submit" disabled={busy || text === state}>Set</button>
            </form>
          )}
          {entity.kind === 'device' && (lost
            ? <button type="button" className="primary" disabled={busy} onClick={() => act('restore', id)}>Bring it back</button>
            : <button type="button" className="break" disabled={busy} onClick={() => act('lose', id)}>Lose it</button>)}
          {entity.kind === 'device' && !lost && (
            <button type="button" className={entity.frozen ? 'primary' : 'break'} disabled={busy} onClick={() => act(entity.frozen ? 'unfreeze' : 'freeze', id)}>
              {entity.frozen ? 'Unfreeze it' : 'Freeze it'}</button>
          )}
        </div>
      )}
      <form className="expect" onSubmit={(e) => { e.preventDefault(); onCheck(id, wanted) }}>
        <label>At this moment I expect {choices ? (
          <select value={wanted} onChange={(e) => setWanted(e.target.value)}>
            {[...new Set([...choices, state])].map((c) => <option key={c} value={c}>{c === LOST ? 'lost' : c.replaceAll('_', ' ')}</option>)}</select>
        ) : <input value={wanted} onChange={(e) => setWanted(e.target.value)} />}</label>
        <button type="submit" disabled={busy || !wanted}>Check</button>
      </form>
      {!!entity.used?.length && (
        <details><summary>Used in {entity.used.length} place{entity.used.length > 1 ? 's' : ''}</summary>
          <ul>{entity.used.map((u) => <li key={u}>{u}</li>)}</ul></details>
      )}
    </section>
  )
}

function step(state: string, way: number) {
  const n = Number(state), size = Math.abs(n) >= 200 ? 100 : Math.abs(n) >= 30 ? 5 : 1
  return Math.round((n + way * size) * 100) / 100
}
