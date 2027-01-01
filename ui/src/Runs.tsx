import { useCallback, useEffect, useMemo, useState } from 'react'
import { House } from './House'
import { api, type Opened } from './api'
import { clock, day, statesAt, type Loss, type Run, type Scenario } from './model'
import { Timeline } from './Timeline'

/** One run, that can be watched again at any moment. */
export function RunView({ run }: { run: Run }) {
  const [until, setUntil] = useState(run.events.length)
  const [device, setDevice] = useState<string | null>(null)
  const [event, setEvent] = useState<number | null>(null)
  const [all, setAll] = useState(false)
  const names = useMemo(() => new Map(run.entities.map((e) => [e.entity_id, e.area ? `${e.name} (${e.area})` : e.name])), [run])
  const name = useCallback((id: string) => names.get(id) ?? id.replaceAll('_', ' '), [names])
  const devices = useMemo(() => new Set(run.entities.filter((e) => e.kind === 'device' || e.kind === 'helper').map((e) => e.entity_id)), [run])
  const states = useMemo(() => statesAt(run.events, until), [run, until])
  const touched = useMemo(() => new Set(run.events.slice(run.boot).flatMap((e) => (e.kind === 'state' ? [e.entity_id] : []))), [run])
  const marks = useMemo(() => run.steps.filter((s) => s.checks.length && s.events[1] <= until)
    .map((s) => ({ at: s.events[1], time: s.time, checks: s.checks })), [run, until])
  const time = until === run.events.length ? run.steps.at(-1)?.time : run.events[Math.max(until - 1, 0)]?.time
  // A whole home is too much here: what moved, and the rest on request.
  const [everything, setEverything] = useState(false)
  const shown = everything ? run.entities : run.entities.filter((e) => touched.has(e.entity_id))

  return (
    <article className="run">
      <header>
        <h2 className={run.ok ? 'pass' : 'fail'}>{run.scenario}</h2>
        {run.error && <p className="notice error">{run.error}</p>}
      </header>
      {run.events.length > run.boot && (
        <div className="scrub">
          <div className="now"><span>{time && day(time)}</span><strong>{time && clock(time)}</strong></div>
          <input type="range" min={run.boot} max={run.events.length} value={until} aria-label="Moment"
            onChange={(e) => setUntil(Number(e.target.value))} />
        </div>
      )}
      <div className="live">
        <div className="left">
          <House entities={shown} states={states} unit={() => ''} selected={device} onSelect={setDevice} touched={touched} />
          {shown.length < run.entities.length && <button type="button" className="quiet" onClick={() => setEverything(true)}>Show the {run.entities.length - shown.length} others, which did not move</button>}
        </div>
        <div className="right">
          <Timeline events={run.events} from={run.boot} until={until} devices={devices} name={name} selected={event} onSelect={setEvent} all={all} onAll={setAll} marks={marks} />
        </div>
      </div>
    </article>
  )
}

export function Report({ runs }: { runs: Run[] }) {
  const [at, setAt] = useState(Math.max(runs.findIndex((r) => !r.ok), 0))
  const failed = runs.filter((r) => !r.ok).length
  return (
    <main className="runs">
      <nav aria-label="Scenarios">
        <h1>{failed ? `${failed} of ${runs.length} scenarios failed` : `All ${runs.length} scenarios passed`}</h1>
        <ul>{runs.map((r, i) => (
          <li key={`${r.file} ${r.scenario}`}><button type="button" className={r.ok ? 'pass' : 'fail'} aria-current={i === at} onClick={() => setAt(i)}>{r.scenario}</button></li>
        ))}</ul>
      </nav>
      {runs[at] && <RunView key={at} run={runs[at]} />}
    </main>
  )
}

type Listed = { file: string; name: string; error?: string; scenario?: Scenario }
type Result = Run | 'running' | { failed: string }
const isRun = (r: Result | undefined): r is Run => typeof r === 'object' && 'events' in r

export function Scenarios({ onOpen }: { onOpen: (opened: Opened) => void }) {
  const [list, setList] = useState<Listed[] | null>(null)
  const [results, setResults] = useState<Record<string, Result>>({})
  const [losses, setLosses] = useState<Record<string, Loss[] | 'running' | { failed: string }>>({})
  const [at, setAt] = useState<string | null>(null)
  const key = (s: Listed) => `${s.file} ${s.name}`
  useEffect(() => {
    api<{ scenarios: Listed[] }>('/api/scenarios').then((r) => { setList(r.scenarios); setAt(r.scenarios[0] ? key(r.scenarios[0]) : null) },
      () => setList([]))
  }, [])

  const play = async (s: Listed) => {
    setResults((r) => ({ ...r, [key(s)]: 'running' }))
    const result: Result = await api<Run>('/api/run', s).catch((e: Error) => ({ failed: e.message }))
    setResults((r) => ({ ...r, [key(s)]: result }))
  }
  const playAll = async () => {
    const left = (list ?? []).filter((s) => !s.error)
    await Promise.all([1, 2, 3].map(async () => { for (let s = left.shift(); s; s = left.shift()) await play(s) }))
  }
  const chaos = async (s: Listed) => {
    setLosses((l) => ({ ...l, [key(s)]: 'running' }))
    const found = await api<Loss[]>('/api/chaos', s).catch((e: Error) => ({ failed: e.message }))
    setLosses((l) => ({ ...l, [key(s)]: found }))
  }

  if (!list) return <p className="notice">Reading your scenarios…</p>
  if (!list.length) return <p className="notice">No scenario yet. Break something in Live, say what you expect, and save it. To save, start with <code>crashtest ui … --scenarios my-scenarios/</code>.</p>
  const chosen = list.find((s) => key(s) === at) ?? list[0]
  const result = results[key(chosen)], loss = losses[key(chosen)]
  const busy = Object.values(results).includes('running')
  return (
    <main className="runs">
      <nav aria-label="Scenarios">
        <button type="button" className="primary" disabled={busy} onClick={() => void playAll()}>Play them all</button>
        <ul>{list.map((s) => {
          const r = results[key(s)]
          return <li key={key(s)}><button type="button" aria-current={s === chosen} className={isRun(r) ? (r.ok ? 'pass' : 'fail') : r === 'running' ? 'running' : ''} onClick={() => setAt(key(s))}>{s.name}</button></li>
        })}</ul>
      </nav>
      <div className="stage">
        {chosen.error ? <p className="notice error">This file cannot be read: {chosen.error}</p> : (
          <div className="deck">
            <button type="button" className="primary" disabled={busy} onClick={() => void play(chosen)}>{result ? 'Play it again' : 'Play it'}</button>
            <button type="button" className="break" disabled={loss === 'running'} onClick={() => void chaos(chosen)}>Lose each device in turn</button>
            <button type="button" onClick={() => onOpen({ file: chosen.file, name: chosen.name, scenario: chosen.scenario! })}>Open it in Live</button>
            <code>{chosen.file}</code>
          </div>
        )}
        {loss === 'running' && <p className="notice">Losing each device of this scenario for five minutes, then waiting half an hour…</p>}
        {loss && loss !== 'running' && (Array.isArray(loss) ? <Losses found={loss} /> : <p className="notice error">{loss.failed}</p>)}
        {result === 'running' && <p className="notice">Playing…</p>}
        {result && result !== 'running' && !isRun(result) && <p className="notice error">{result.failed}</p>}
        {isRun(result) ? <RunView key={key(chosen) + result.events.length} run={result} /> : !result && !loss && !chosen.error && <h2 className="title">{chosen.name}</h2>}
      </div>
    </main>
  )
}

export function Losses({ found }: { found: Loss[] }) {
  if (!found.length) return <p className="notice">This scenario touches no device, so there is nothing to lose.</p>
  const order = (l: Loss) => (l.stuck.length || l.errors.length ? 0 : l.reactions.length ? 1 : 2)
  return (
    <section className="losses" aria-label="What each loss does">
      {[...found].sort((a, b) => order(a) - order(b)).map((l) => (
        <div key={`${l.entity_id} ${l.situation ?? ''}`} className={order(l) === 0 ? 'fail' : ''}>
          <h3>Without <code>{l.entity_id}</code>{l.situation && <small>, in “{l.situation}”</small>}</h3>
          <ul>
            {l.stuck.map((s) => <li key={s.entity_id} className="bad"><code>{s.entity_id}</code> was {s.before}. It stays {s.after}, even once the device is back.</li>)}
            {l.errors.map((e) => <li key={e} className="bad">Breaks: {e}</li>)}
            {l.reactions.map((r) => <li key={r}>{r.replace('-> ', '')}</li>)}
            {order(l) === 2 && <li>Nothing changes.</li>}
          </ul>
        </div>
      ))}
    </section>
  )
}
