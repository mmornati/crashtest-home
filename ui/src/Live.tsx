import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { stringify } from 'yaml'
import { Bench } from './Bench'
import { House } from './House'
import { api, useLive } from './live'
import { clock, day, LOST, type Check, type Event } from './model'
import { Timeline, type Mark } from './Timeline'

const SPEEDS = [[1, 'Real time'], [60, '1 min per second'], [600, '10 min per second']] as const
const TICK = 500

export function LiveHome() {
  const { live, act: order, start, forget } = useLive(true)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState<number>(60)
  const [device, setDevice] = useState<string | null>(null)
  const [event, setEvent] = useState<number | null>(null)
  const [all, setAll] = useState(false)
  const [marks, setMarks] = useState<Mark[]>([])
  const ready = live.status === 'ready'
  const act = useCallback((verb: string, arg?: unknown) => { setEvent(null); return order(verb, arg) }, [order])

  const names = useMemo(() => new Map(live.entities.map((e) => [e.entity_id, e.area ? `${e.name} (${e.area})` : e.name])), [live.entities])
  const name = useCallback((id: string) => names.get(id) ?? id.replaceAll('_', ' '), [names])
  const units = useMemo(() => new Map(live.entities.map((e) => [e.entity_id, e.attributes?.unit_of_measurement ? ` ${e.attributes.unit_of_measurement}` : ''])), [live.entities])
  const devices = useMemo(() => new Set(live.entities.filter((e) => e.kind === 'device' || e.kind === 'helper').map((e) => e.entity_id)), [live.entities])
  const touched = useMemo(() => new Set(live.events.slice(live.from).flatMap((e: Event) => (e.kind === 'state' ? [e.entity_id] : []))), [live.events, live.from])
  const networks = useMemo(() => {
    const found = new Map<string, string[]>()
    for (const e of live.entities) if (e.kind === 'device' && e.platform) found.set(e.platform, [...(found.get(e.platform) ?? []), e.entity_id])
    return [...found].filter(([, ids]) => ids.length > 1).sort(([a], [b]) => a.localeCompare(b))
  }, [live.entities])
  const current = live.entities.find((e) => e.entity_id === device)

  // One tick at a time: a busy home simply plays slower.
  const busy = useRef(false)
  useEffect(() => {
    if (!playing || !ready) return
    const timer = setInterval(async () => {
      if (busy.current) return
      busy.current = true
      await act('wait', `${(speed * TICK) / 1000}s`)
      busy.current = false
    }, TICK)
    return () => clearInterval(timer)
  }, [playing, speed, act, ready])
  useEffect(() => { if (live.error) setPlaying(false) }, [live.error])

  const expect = async (id: string, state: string) => {
    const checks: Check[] = await act('expect', { [id]: state })
    setMarks((m) => [...m, { at: live.events.length, time: live.time, checks }])
  }
  const again = () => { setPlaying(false); setMarks([]); setEvent(null); void start(live.start) }

  if (live.status === 'closed') return <p className="notice">The simulation has stopped. Start <code>crashtest ui</code> again, then reload this page.</p>
  if (live.status === 'starting' && !live.error) return <p className="notice">Starting Home Assistant with your config…</p>
  if (!ready) return <p className="notice error">Your home did not start: {live.error}</p>

  return (
    <>
      <div className="deck">
        <div className="now"><span>{day(live.time)}</span><strong>{clock(live.time)}</strong></div>
        <button type="button" className="primary" onClick={() => setPlaying(!playing)}>{playing ? 'Pause' : 'Play'}</button>
        <label>Speed <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))}>
          {SPEEDS.map(([value, text]) => <option key={value} value={value}>{text}</option>)}</select></label>
        <div className="jumps">
          {['10min', '1h', '6h'].map((d) => <button type="button" key={d} disabled={live.busy || playing} onClick={() => void act('wait', d)}>+{d.replace('min', ' min').replace(/h$/, ' h')}</button>)}
          <button type="button" disabled={live.busy || playing} onClick={() => void act('next')}>Next action</button>
        </div>
        {networks.length > 0 && <Network networks={networks} lost={(ids) => ids.every((id) => live.entities.find((e) => e.entity_id === id)?.state === LOST)} busy={live.busy} act={act} />}
        <button type="button" className="quiet" onClick={again}>Start over</button>
      </div>
      {live.error && <p className="notice error" role="alert">{live.error} <button type="button" className="quiet" onClick={forget}>Dismiss</button></p>}
      {live.home!.invalid.length > 0 && <p className="notice error">Home Assistant refuses {live.home!.invalid.length} of your automations: {live.home!.invalid.join(', ')}</p>}
      <main className="live">
        <div className="left">
          <House entities={live.entities} unit={(id) => units.get(id) ?? ''} selected={device} onSelect={setDevice} touched={touched} />
        </div>
        <div className="right">
          {current ? <Bench entity={current} unit={units.get(current.entity_id) ?? ''} busy={live.busy && !playing} act={(v, a) => void act(v, a)} onCheck={(id, s) => void expect(id, s)} />
            : <section className="bench empty"><p>Pick a device to change it, or to make it disappear.</p></section>}
          <Timeline events={live.events} from={live.from} devices={devices} name={name} selected={event} onSelect={setEvent} all={all} onAll={setAll} marks={marks} follow />
          <Recording steps={live.steps} start={live.start} timeZone={live.timeZone} />
        </div>
      </main>
    </>
  )
}

function Network({ networks, lost, busy, act }: {
  networks: [string, string[]][]; lost: (ids: string[]) => boolean; busy: boolean; act: (verb: string, arg?: unknown) => unknown
}) {
  const [chosen, setChosen] = useState(networks[0][0])
  const ids = networks.find(([n]) => n === chosen)?.[1] ?? []
  const down = lost(ids)
  return (
    <div className="network">
      <select value={chosen} aria-label="Network" onChange={(e) => setChosen(e.target.value)}>
        {networks.map(([n, all]) => <option key={n} value={n}>{n} ({all.length} devices)</option>)}
      </select>
      <button type="button" className={down ? 'primary' : 'break'} disabled={busy} onClick={() => void act(down ? 'restore' : 'lose', ids)}>
        {down ? 'Bring the network back' : 'Lose the network'}</button>
    </div>
  )
}

function Recording({ steps, start, timeZone }: { steps: Record<string, unknown>[]; start: string; timeZone: string | null }) {
  const [name, setName] = useState('')
  const [said, setSaid] = useState<{ ok: boolean; text: string } | null>(null)
  const [open, setOpen] = useState(false)
  const checks = steps.some((s) => Object.keys(s)[0].startsWith('expect'))
  const scenario = { scenario: name || 'New scenario', start, ...(timeZone ? { time_zone: timeZone } : {}), steps }
  if (steps.length === 0) return null

  const save = async () => {
    try {
      const { file } = await api<{ file: string }>('/api/scenarios', scenario)
      setSaid({ ok: true, text: `Saved in ${file}. Your CI can play it now.` })
    } catch (err) { setSaid({ ok: false, text: (err as Error).message }) }
  }
  return (
    <section className="recording" aria-label="Scenario being recorded">
      <header>
        <h2>Your scenario so far, {steps.length} step{steps.length > 1 ? 's' : ''}</h2>
        <button type="button" className="quiet" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? 'Hide the YAML' : 'Show the YAML'}</button>
      </header>
      {open && <pre>{stringify(scenario, { lineWidth: 100 })}</pre>}
      <form onSubmit={(e) => { e.preventDefault(); void save() }}>
        <input value={name} onChange={(e) => { setName(e.target.value); setSaid(null) }} placeholder="The sensor dies, the heater stops" aria-label="Name of the scenario" />
        <button type="submit" className="primary" disabled={!name || !checks}>Save scenario</button>
      </form>
      {!checks && <p className="hint">Nothing is checked yet. Pick a device and say what you expect of it.</p>}
      {said && <p className={said.ok ? 'said' : 'said error'} role="status">{said.text}</p>}
    </section>
  )
}
