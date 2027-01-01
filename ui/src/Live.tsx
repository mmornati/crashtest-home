import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { stringify } from 'yaml'
import { Bench } from './Bench'
import { House } from './House'
import { api, useLive, type Opened } from './api'
import { clock, day, LOST, say, type Check, type Entity, type Event, type Scenario, type Step } from './model'
import { Timeline, type Mark } from './Timeline'

const SPEEDS = [[1, 'Real time'], [60, '1 min per second'], [600, '10 min per second']] as const
const TICK = 500

export function LiveHome({ opened }: { opened: Opened | null }) {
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
    const found = new Map<string, Entity[]>()
    for (const e of live.entities) if (e.kind === 'device' && e.platform) found.set(e.platform, [...(found.get(e.platform) ?? []), e])
    const used = (all: Entity[]) => all.filter((e) => e.used?.length).length
    return [...found].filter(([, all]) => all.length > 1).map(([name, all]) => ({ name, all, used: used(all) }))
      .filter((n, _, every) => n.used > 0 || !every.some((x) => x.used > 0))
      .sort((a, b) => b.used - a.used || a.name.localeCompare(b.name))
  }, [live.entities])
  const known = useMemo(() => live.entities.filter((e) => e.kind === 'device' && e.used?.length), [live.entities])
  const silent = known.filter((e) => e.state === 'unknown').length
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
  const [file, setFile] = useState<Opened | null>(null)
  const restart = useCallback(async (at?: string, scenario?: Scenario) => {
    setPlaying(false); setMarks([]); setEvent(null)
    const played = await start(at, scenario)
    setMarks(played.filter((s) => s.checks.length).map((s) => ({ at: s.events[1], time: s.time, checks: s.checks })))
  }, [start])
  useEffect(() => { if (opened) { setFile(opened); void restart(undefined, opened.scenario) } }, [opened, restart])
  const again = () => { setFile(null); void restart(live.start) }
  const without = (at: number) => void restart(undefined, {
    scenario: 'New scenario', ...live.base, start: live.start, steps: live.steps.filter((_, i) => i !== at),
  })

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
        {networks.length > 0 && <Network networks={networks} busy={live.busy} act={act} />}
        <button type="button" className="quiet" onClick={again}>Start over</button>
      </div>
      {live.error && <p className="notice error" role="alert">{live.error} <button type="button" className="quiet" onClick={forget}>Dismiss</button></p>}
      {live.home!.invalid.length > 0 && <p className="notice error">Home Assistant refuses {live.home!.invalid.length} of your automations: {live.home!.invalid.join(', ')}</p>}
      <main className="live">
        <div className="left">
          {silent > known.length / 3 && <p className="hint">{silent} devices have no value yet. <code>crashtest import</code> reads the real ones from your Home Assistant.</p>}
          <House entities={live.entities} unit={(id) => units.get(id) ?? ''} selected={device} onSelect={setDevice} touched={touched} />
        </div>
        <div className="right">
          {current ? <Bench entity={current} unit={units.get(current.entity_id) ?? ''} busy={live.busy && !playing} act={(v, a) => void act(v, a)} onCheck={(id, s) => void expect(id, s)} />
            : <section className="bench empty"><p>Pick a device to change it, or to make it disappear.</p></section>}
          <Timeline events={live.events} from={live.from} devices={devices} name={name} selected={event} onSelect={setEvent} all={all} onAll={setAll} marks={marks} follow />
          <Recording key={file ? `${file.file} ${file.name}` : ''} steps={live.steps} base={live.base} start={live.start} timeZone={live.timeZone}
            file={file} name={name} busy={live.busy || playing} onRemove={without} />
        </div>
      </main>
    </>
  )
}

function Network({ networks, busy, act }: {
  networks: { name: string; all: Entity[]; used: number }[]; busy: boolean; act: (verb: string, arg?: unknown) => unknown
}) {
  const [chosen, setChosen] = useState(networks[0].name)
  const network = networks.find((n) => n.name === chosen) ?? networks[0]
  const down = network.all.every((e) => e.state === LOST)
  return (
    <div className="network">
      <select value={network.name} aria-label="Network" onChange={(e) => setChosen(e.target.value)}>
        {networks.map((n) => <option key={n.name} value={n.name}>{n.name} ({n.used ? `${n.used} used` : n.all.length})</option>)}
      </select>
      <button type="button" className={down ? 'primary' : 'break'} disabled={busy} onClick={() => void act(down ? 'restore' : 'lose', { network: network.name })}>
        {down ? 'Bring the network back' : 'Lose the network'}</button>
    </div>
  )
}

function Recording({ steps, base, start, timeZone, file, name: nameOf, busy, onRemove }: {
  steps: Step[]; base: Record<string, unknown>; start: string; timeZone: string | null; file: Opened | null
  name: (id: string) => string; busy: boolean; onRemove: (at: number) => void
}) {
  const [name, setName] = useState(file?.name ?? '')
  const [said, setSaid] = useState<{ ok: boolean; text: string } | null>(null)
  const [open, setOpen] = useState(false)
  const [target, setTarget] = useState(file && { file: file.file, name: file.name })
  const checks = steps.some((s) => Object.keys(s)[0].startsWith('expect'))
  const scenario = { ...(timeZone ? { time_zone: timeZone } : {}), ...base, scenario: name || 'New scenario', start, steps }
  const { scenario: title, start: begins, ...rest } = scenario
  const written = { scenario: title, start: begins, ...rest }
  if (steps.length === 0) return null

  const save = async () => {
    try {
      const r = await api<{ file: string; replaced?: boolean }>(target ? '/api/scenarios/replace' : '/api/scenarios',
        target ? { ...target, scenario: written } : written)
      if (target) setTarget({ file: r.file, name })
      setSaid({ ok: true, text: target && !r.replaced
        ? `Saved in ${r.file}. ${target.file} holds other scenarios or notes, so it was left as it is.` : `Saved in ${r.file}. Your CI can play it now.` })
    } catch (err) { setSaid({ ok: false, text: (err as Error).message }) }
  }
  return (
    <section className="recording" aria-label="Scenario being recorded">
      <header>
        <h2>{target ? `Changing ${target.file}` : 'Your scenario so far'}, {steps.length} step{steps.length > 1 ? 's' : ''}</h2>
        <button type="button" className="quiet" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? 'Hide the YAML' : 'Show the YAML'}</button>
      </header>
      {open ? <pre>{stringify(written, { lineWidth: 100 })}</pre> : (
        <ol className="steps">{steps.map((s, i) => (
          <li key={i}><span>{say(s, nameOf)}</span>
            <button type="button" className="quiet" disabled={busy} aria-label={`Remove: ${say(s, nameOf)}`} onClick={() => onRemove(i)}>Remove</button></li>
        ))}</ol>
      )}
      <form onSubmit={(e) => { e.preventDefault(); void save() }}>
        <input value={name} onChange={(e) => { setName(e.target.value); setSaid(null) }} placeholder="The sensor dies, the heater stops" aria-label="Name of the scenario" />
        <button type="submit" className="primary" disabled={!name || !checks}>Save scenario</button>
      </form>
      {!checks && <p className="hint">Nothing is checked yet. Pick a device and say what you expect of it.</p>}
      {said && <p className={said.ok ? 'said' : 'said error'} role="status">{said.text}</p>}
    </section>
  )
}
