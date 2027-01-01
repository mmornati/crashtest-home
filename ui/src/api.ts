import { useCallback, useEffect, useRef, useState } from 'react'
import { duration, record, seconds, type Check, type Entity, type Event, type Scenario, type Step, type StepRun, type Summary } from './model'

type Reply = {
  id?: number; error?: string; time: string; events: Event[]; entities?: Entity[]; home?: Summary
  start?: string; time_zone?: string | null; checks?: Check[]; boot?: number; played?: StepRun[]; failed?: string
}
export type Opened = { file: string; name: string; scenario: Scenario }
export type Live = {
  status: 'starting' | 'ready' | 'closed'; busy: boolean; error: string | null
  time: string; start: string; timeZone: string | null; home: Summary | null
  events: Event[]; from: number; entities: Entity[]; steps: Step[]; base: Record<string, unknown>
}
const EMPTY: Live = {
  status: 'starting', busy: true, error: null, time: '', start: '', timeZone: null, home: null,
  events: [], from: 0, entities: [], steps: [], base: {},
}

export function useLive(enabled: boolean) {
  const [live, setLive] = useState<Live>(EMPTY)
  const socket = useRef<WebSocket | null>(null)
  const waiting = useRef(new Map<number, (r: Reply) => void>())
  const count = useRef(0)
  const time = useRef('')

  const send = useCallback((order: object) => new Promise<Reply>((resolve) => {
    const id = ++count.current
    waiting.current.set(id, resolve)
    socket.current?.send(JSON.stringify({ id, ...order }))
  }), [])

  /** A new home; or a home where this scenario has just been played, to go on from there. */
  const start = useCallback(async (at?: string, scenario?: Scenario): Promise<StepRun[]> => {
    setLive({ ...EMPTY })
    const r = await send({ do: 'start', start: at, scenario })
    time.current = r.time
    if (r.error) { setLive({ ...EMPTY, busy: false, error: r.error }); return [] }
    const { steps = [], start: _, ...base } = scenario ?? {}
    setLive({
      ...EMPTY, status: 'ready', busy: false, error: r.failed ?? null, time: r.time, start: r.start!, timeZone: r.time_zone ?? null,
      home: r.home!, entities: r.entities!, events: r.events, from: r.boot ?? r.events.length, steps, base,
    })
    return r.played ?? []
  }, [send])

  useEffect(() => {
    if (!enabled) return
    const ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/api/live`)
    socket.current = ws
    ws.onopen = () => void start()
    ws.onmessage = (m) => {
      const reply = JSON.parse(m.data) as Reply
      waiting.current.get(reply.id!)?.(reply)
      waiting.current.delete(reply.id!)
    }
    ws.onclose = () => { if (socket.current === ws) setLive((l) => ({ ...l, status: 'closed', busy: false })) }
    return () => { socket.current = null; ws.close() }
  }, [enabled, start])

  /** One order; what it did goes in the timeline, and in the recording unless `quiet`. */
  const act = useCallback(async (verb: string, arg?: unknown): Promise<Check[]> => {
    setLive((l) => ({ ...l, busy: true, error: null }))
    const before = time.current
    const r = await send(verb === 'next' ? { do: 'next' } : { do: verb, arg })
    time.current = r.time ?? before
    setLive((l) => {
      const events = r.events.length ? [...l.events, ...r.events] : l.events
      const states = new Map(r.events.flatMap((e) => (e.kind === 'state' ? [[e.entity_id, e.new] as const] : [])))
      // "Next action" stops wherever that is; a scenario needs a duration.
      const step: Step = verb === 'next' ? { wait: duration(Math.max(seconds(before, r.time), 0) + 1) } : { [verb]: arg }
      const ids = new Set(typeof arg === 'string' ? [arg] : Array.isArray(arg) ? arg : [])
      const frozen = { freeze: true, unfreeze: false, restore: false, lose: false }[verb]
      const moved = states.size || (frozen !== undefined && !r.error)
      return {
        ...l, busy: false, error: r.error ?? null, time: r.time ?? l.time, events,
        entities: !moved ? l.entities : l.entities.map((e) => (states.has(e.entity_id) || ids.has(e.entity_id) ? {
          ...e, state: states.has(e.entity_id) ? states.get(e.entity_id) ?? 'unavailable' : e.state,
          frozen: ids.has(e.entity_id) ? frozen ?? e.frozen : e.frozen } : e)),
        steps: r.error ? l.steps : record(l.steps, step),
      }
    })
    return r.checks ?? []
  }, [send])

  const forget = useCallback(() => setLive((l) => ({ ...l, error: null })), [])
  return { live, act, start, forget }
}

export async function api<T>(path: string, body?: unknown): Promise<T> {
  const answer = await fetch(path, body === undefined ? undefined : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
  if (!answer.ok) throw new Error((await answer.text()) || answer.statusText)
  return answer.json() as Promise<T>
}
