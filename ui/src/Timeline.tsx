import { Fragment, useEffect, useMemo, useRef } from 'react'
import { chain, clock, day, family, LOST, title, worthShowing, type Check, type Event } from './model'

export type Mark = { at: number; time: string; checks: Check[] }

export function Timeline({ events, from, until, devices, name, selected, onSelect, all, onAll, marks = [], follow }: {
  events: Event[]; from: number; until?: number; devices: Set<string>; name: (id: string) => string
  selected: number | null; onSelect: (n: number | null) => void
  all: boolean; onAll: (all: boolean) => void; marks?: Mark[]; follow?: boolean
}) {
  const shown = useMemo(() => {
    const part = until === undefined ? events : events.slice(0, until)
    return all ? part.slice(from) : worthShowing(part, from, devices)
  }, [events, from, until, devices, all])
  const kin = useMemo(() => (selected === null ? null : family(events, selected)), [events, selected])
  const visible = shown.slice(-400)
  // Follow by moving the list itself: the page must stay where it is.
  const box = useRef<HTMLElement>(null)
  useEffect(() => { if (follow && box.current) box.current.scrollTop = box.current.scrollHeight }, [visible.length, marks.length, follow])

  let lastDay = '', mark = 0
  const due = (n: number) => {
    const found: Mark[] = []
    while (mark < marks.length && marks[mark].at <= n) found.push(marks[mark++])
    return found
  }
  const checks = (list: Mark[]) => list.flatMap((m) => m.checks.map((c, i) => (
    <li key={`${m.at}-${m.time}-${i}-${c.text}`} className={`check ${c.ok ? 'pass' : 'fail'}`}>
      <time>{clock(m.time)}</time><span>{c.ok ? 'As expected' : 'Not as expected'}: {c.text}{c.ok ? '' : `, got ${c.got}`}</span>
    </li>
  )))

  return (
    <section ref={box} className="timeline" aria-label="What happened">
      <header>
        <h2>What happened</h2>
        <label><input type="checkbox" checked={all} onChange={(e) => onAll(e.target.checked)} /> Show every event</label>
      </header>
      {visible.length === 0 && marks.length === 0 && (
        <p className="hint">Nothing yet. Pick a device and change it, or let time pass: what your automations do shows up here.</p>
      )}
      {visible.length < shown.length && <p className="hint">The last {visible.length} of {shown.length}.</p>}
      <ol>
        {visible.map((e) => {
          const passed = checks(due(e.n))
          const today = day(e.time)
          const newDay = today !== lastDay
          lastDay = today
          const kind = e.kind === 'state' && e.new === LOST ? 'lost' : e.kind === 'state' && e.cause === undefined ? 'cause' : e.kind
          return (
            <Fragment key={e.n}>
              {passed}
              {newDay && <li className="day">{today}</li>}
              <li className={`${kind}${kin ? (kin.has(e.n) ? ' kin' : ' other') : ''}`}>
                <button type="button" aria-expanded={selected === e.n} onClick={() => onSelect(selected === e.n ? null : e.n)}>
                  <time>{clock(e.time)}</time>
                  <span className="what">{title(e, name)}</span>
                </button>
                {selected === e.n && <Why events={events} n={e.n} name={name} />}
              </li>
            </Fragment>
          )
        })}
        {checks(due(Infinity))}
      </ol>
    </section>
  )
}

function Why({ events, n, name }: { events: Event[]; n: number; name: (id: string) => string }) {
  const shown = useRef<HTMLDivElement>(null)
  useEffect(() => { shown.current?.scrollIntoView({ block: 'nearest' }) }, [n]) // it opens under its line: maybe out of sight
  const path = chain(events, n)
  const e = events[n]
  return (
    <div className="why" ref={shown}>
      {path.length > 1 ? (
        <>
          <h3>Why</h3>
          <ol>{path.map((c) => <li key={c.n}><time>{clock(c.time)}</time> {title(c, name)}
            {c.kind === 'automation' && <small> triggered by {c.trigger}</small>}</li>)}</ol>
        </>
      ) : <p>{e.kind === 'automation' ? `Started by itself: ${e.trigger}.` : 'This is where it starts.'}</p>}
      {e.kind === 'call' && <pre>{e.action}{'\n'}{JSON.stringify(e.data, null, 1)}</pre>}
      {e.kind === 'state' && <pre>{e.entity_id}: {String(e.old)} then {String(e.new)}</pre>}
    </div>
  )
}
