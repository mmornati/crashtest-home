import { useCallback, useEffect, useState } from 'react'
import { api } from './api'
import { heard, t, verdict } from './i18n'
import type { Checkup, Finding } from './model'
import { Losses } from './Runs'

const FEW = 12

export function Analysis({ check }: { check: Checkup }) {
  const broken = check.findings.filter((f) => f.level === 'broken').length, risks = check.findings.length - broken
  const { home, scenarios, coverage } = check
  const silent = home.devices - new Set(check.losses.map((l) => l.entity_id)).size
  return (
    <main className="analysis">
      <h1>{broken || risks ? t.score(broken, risks) : t.allGood}</h1>
      <p>{t.facts(home.automations, home.scripts, home.devices)}</p>
      {!check.knows_devices && <p className="hint">{t.guessed}</p>}
      {home.assumed > 0 && <p className="hint">{t.assumed(home.assumed, home.all_devices)}{home.assumed > home.all_devices / 4 && t.readReal}</p>}
      {home.unknown > home.devices / 10 && <p className="hint">{t.unknown(home.unknown)}</p>}
      {Object.entries(t.groups).map(([kind, [title, help]]) => (
        <Group key={kind} title={title} help={help} found={check.findings.filter((f) => f.kind === kind)} />
      ))}
      <section>
        <h2>{t.cover}</h2>
        {scenarios.total === 0 ? <p>{t.noneYet}</p> : (
          <p>{t.covered(scenarios.passed, scenarios.total, coverage.played, coverage.automations)}</p>
        )}
        {scenarios.total > 0 && coverage.never.length > 0 && (
          <details><summary>{t.never(coverage.never.length)}</summary>
            <ul className="plain">{coverage.never.map((n) => <li key={n}>{n}</li>)}</ul></details>
        )}
      </section>
      {check.losses.length > 0 && (
        <section>
          <h2>{t.whenLost}</h2>
          <p>{t.silent(silent)}</p>
          <Losses found={check.losses} />
        </section>
      )}
    </main>
  )
}

/** What was found, in this language. A scenario lists its checks; the errors are Home Assistant's own words. */
function told(f: Finding): string {
  if (f.kind === 'error' || f.kind === 'breaks') return f.text
  if (f.kind !== 'scenario') return heard(f.text)
  return f.text.split('; ').map((check) => {
    const [, what, got] = /^(.+), got (.*)$/s.exec(check) ?? []
    return what === undefined ? verdict(check) : t.notAsExpected(verdict(what), verdict(got))
  }).join('; ')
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
            <h3>{f.kind === 'breaks' ? heard(f.subject) : f.subject}</h3>
            <p>{told(f)}</p>
            {f.where.length > 0 && <p className="hint">{t.where(f.where.slice(0, 4).map(heard).join(', '))}{f.where.length > 4 && t.more(f.where.length - 4)}</p>}
          </li>
        ))}
      </ul>
      {!all && found.length > FEW && <button type="button" className="quiet" onClick={() => setAll(true)}>{t.showAll(found.length)}</button>}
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
        <button type="button" className="primary" disabled={now.running} onClick={begin}>{now.result ? t.analyseAgain : t.analyse}</button>
        {now.running && <span role="status">{t.now(heard(now.doing ?? ''))}</span>}
      </div>
      {now.error && <p className="notice error">{now.error}</p>}
      {now.result ? <Analysis check={now.result} /> : !now.running && (
        <p className="notice hint">{t.about}</p>
      )}
    </>
  )
}
