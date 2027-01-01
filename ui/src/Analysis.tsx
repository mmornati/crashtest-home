import { useCallback, useEffect, useState } from 'react'
import { api } from './api'
import type { Checkup, Finding } from './model'
import { Losses } from './Runs'

const GROUPS: [kind: string, title: string, help: string][] = [
  ['scenario', 'Scenarios that fail', 'Your home does not do what you wrote down.'],
  ['refused', 'Refused by Home Assistant', 'These never run.'],
  ['action', 'Actions that do not exist', 'The automation stops there.'],
  ['missing', 'Entities that do not exist', 'Renamed, removed or disabled. What reads them gets nothing.'],
  ['error', 'Errors on an ordinary day', 'Every device is in its place, and still something fails. A device without a value yet counts, as after a restart.'],
  ['breaks', 'Breaks when a device is lost', 'Each device was lost for two minutes.'],
  ['stuck', 'Never recovers after a loss', 'The device came back. This did not.'],
]
const FEW = 12

export function Analysis({ check }: { check: Checkup }) {
  const broken = check.findings.filter((f) => f.level === 'broken').length, risks = check.findings.length - broken
  const { home, scenarios, coverage } = check
  const silent = home.devices - new Set(check.losses.map((l) => l.entity_id)).size
  return (
    <main className="analysis">
      <h1>{broken || risks ? `${broken} broken, ${risks} at risk` : 'Nothing broken, nothing at risk'}</h1>
      <p>{home.automations} automations, {home.scripts} scripts and the {home.devices} devices they use, each lost in turn.</p>
      {!check.knows_devices && <p className="hint">Your devices were guessed from the config, so missing entities cannot be found. Add <code>crashtest/devices.json</code>, made by <code>crashtest import</code>.</p>}
      {home.assumed > 0 && <p className="hint">{home.assumed} of {home.all_devices} entities had no value: they start from a plausible one (20 °C, 0 W, closed).{home.assumed > home.all_devices / 4 && <> <code>crashtest import</code> reads the real ones.</>}</p>}
      {home.unknown > home.devices / 10 && <p className="hint">{home.unknown} of these devices still had no value: losing them says little.</p>}
      {GROUPS.map(([kind, title, help]) => (
        <Group key={kind} title={title} help={help} found={check.findings.filter((f) => f.kind === kind)} />
      ))}
      <section>
        <h2>What your scenarios cover</h2>
        {scenarios.total === 0 ? <p>No scenario yet: nothing says what your home should do.</p> : (
          <p>{scenarios.passed} of {scenarios.total} scenarios passed. They make {coverage.played} of {coverage.automations} automations run.</p>
        )}
        {scenarios.total > 0 && coverage.never.length > 0 && (
          <details><summary>{coverage.never.length} automations that no scenario makes run</summary>
            <ul className="plain">{coverage.never.map((n) => <li key={n}>{n}</li>)}</ul></details>
        )}
      </section>
      {check.losses.length > 0 && (
        <section>
          <h2>What your home does when a device is lost</h2>
          <p>{silent} devices can go without any reaction. These cannot:</p>
          <Losses found={check.losses} />
        </section>
      )}
    </main>
  )
}

function Group({ title, help, found }: { title: string; help: string; found: Finding[] }) {
  const [all, setAll] = useState(false)
  if (!found.length) return null
  return (
    <section>
      <h2>{title} <span className="count">{found.length}</span></h2>
      <p className="hint">{help}</p>
      <ul className="found">
        {(all ? found : found.slice(0, FEW)).map((f) => (
          <li key={f.subject + f.text} className={f.level === 'broken' ? 'bad' : ''}>
            <h3>{f.subject}</h3>
            <p>{f.text}</p>
            {f.where.length > 0 && <p className="hint">In {f.where.slice(0, 4).join(', ')}{f.where.length > 4 ? ` and ${f.where.length - 4} more` : ''}</p>}
          </li>
        ))}
      </ul>
      {!all && found.length > FEW && <button type="button" className="quiet" onClick={() => setAll(true)}>Show all {found.length}</button>}
    </section>
  )
}

type Progress = { running: boolean; doing: string | null; error: string | null; result: Checkup | null }

/** Asks the server for the analysis: it takes minutes on a big home, and goes on if this page is left. */
export function Analyse() {
  const [now, setNow] = useState<Progress | null>(null)
  const look = useCallback(() => api<Progress>('/api/check').then(setNow, (e: Error) => setNow({ running: false, doing: null, error: e.message, result: null })), [])
  useEffect(() => { void look() }, [look])
  useEffect(() => {
    if (!now?.running) return
    const timer = setTimeout(() => void look(), 1000)
    return () => clearTimeout(timer)
  }, [now, look])
  if (!now) return null
  const begin = () => void api<Progress>('/api/check', {}).then(setNow, (e: Error) => setNow({ ...now, error: e.message }))
  return (
    <>
      <div className="deck">
        <button type="button" className="primary" disabled={now.running} onClick={begin}>{now.result ? 'Analyse it again' : 'Analyse my home'}</button>
        {now.running && <span role="status">Now {now.doing}…</span>}
      </div>
      {now.error && <p className="notice error">{now.error}</p>}
      {now.result ? <Analysis check={now.result} /> : !now.running && (
        <p className="notice hint">Looks for what is broken, then loses each device that your config uses, one at a time. It also plays your scenarios. A few minutes on a big home.</p>
      )}
    </>
  )
}
