// What happened, and how to read it. No React here, so that it is easy to test.
import { t } from './i18n'

export type Cause = { cause?: number }
export type Event = { n: number; time: string } & Cause & (
  | { kind: 'state'; entity_id: string; old: string | null; new: string | null }
  | { kind: 'call'; action: string; data: Record<string, unknown> }
  | { kind: 'automation'; entity_id: string; name: string; trigger: string }
  | { kind: 'log'; level: string; logger: string; text: string }
)
export type Kind = 'device' | 'computed' | 'helper' | 'automation' | 'script' | 'scene'
export type Entity = {
  entity_id: string; name: string; kind: Kind; area?: string | null; platform?: string | null
  state?: string; attributes?: Record<string, unknown>
  device?: string | null; used?: string[]; frozen?: boolean
}
export type Check = { text: string; ok: boolean; got: string }
export type StepRun = { step: string; arg: unknown; began: string; time: string; events: [number, number]; checks: Check[] }
export type Run = {
  scenario: string; file: string; ok: boolean; error: string | null; boot: number
  home: Summary | null; steps: StepRun[]; events: Event[]; entities: Entity[]; ha_version?: string
}
export type Summary = { automations: number; invalid: string[]; scripts: number; dummies: number }
export type Loss = {
  entity_id: string; situation?: string; errors: string[]; reactions: string[]
  stuck: { entity_id: string; before: string; after: string }[]
}
export type Finding = { level: 'broken' | 'risk'; kind: string; subject: string; text: string; where: string[] }
export type Checkup = {
  home: Summary & { devices: number; unknown: number; assumed: number; all_devices: number }; knows_devices: boolean
  findings: Finding[]; losses: Loss[]
  scenarios: { total: number; passed: number }
  coverage: { automations: number; played: number; never: string[] }
}
export type Step = Record<string, unknown>

export type Scenario = { scenario: string; start: string; steps: Step[]; time_zone?: string } & Record<string, unknown>

/** A step of a scenario, in words. */
export function say(step: Step, name: (id: string) => string): string {
  const [verb, arg] = Object.entries(step)[0]
  const many = (v: unknown) => {
    if (v && typeof v === 'object' && !Array.isArray(v)) return t.everythingOn(String((v as { network?: string }).network))
    const ids = listed(v)
    return ids.length > 3 ? t.manyDevices(ids.length) : ids.map(name).join(', ')
  }
  const pairs = (v: unknown, link: string) => Object.entries(v as object).map(([id, value]) =>
    `${name(id)} ${link} ${typeof value === 'boolean' ? (value ? t.on : t.off) : typeof value === 'object' ? JSON.stringify(value) : value}`).join(', ')
  const call = (v: unknown) => (typeof v === 'string' ? v : Object.entries(v as object).map(([k, x]) => (k === 'action' ? x : k === 'entity_id' ? name(String(x)) : `${k} ${x}`)).join(', '))
  switch (verb) {
    case 'set': return pairs(arg, t.becomes)
    case 'lose': return t.sayLose(many(arg))
    case 'restore': return t.sayRestore(many(arg))
    case 'freeze': return t.sayFreeze(many(arg))
    case 'unfreeze': return t.sayUnfreeze(many(arg))
    case 'wait': return t.sayWait(String(arg))
    case 'until': return t.sayUntil(String(arg))
    case 'expect': return t.sayExpect(pairs(arg, t.toBe))
    case 'expect_called': return t.sayCalled(call(arg))
    case 'expect_not_called': return t.sayNotCalled(call(arg))
    default: return `${verb.replaceAll('_', ' ')}: ${typeof arg === 'string' ? arg : JSON.stringify(arg)}`
  }
}

export const LOST = 'unavailable'
const ACTIVE = new Set(['on', 'open', 'unlocked', 'cleaning', 'playing', 'mowing', 'heat', 'cool', 'heat_cool', 'auto', 'dry', 'home'])
const PLAIN = new Set(['off', 'closed', 'locked', 'docked', 'idle', 'paused', 'not_home', 'standby', 'unknown'])

export type Look = 'active' | 'rest' | 'value' | 'lost'
export const look = (state: string | null | undefined): Look =>
  state === LOST || state == null ? 'lost' : ACTIVE.has(state) ? 'active' : PLAIN.has(state) ? 'rest' : 'value'

export const domain = (id: string) => id.split('.')[0]
export const listed = (v: unknown): string[] => (Array.isArray(v) ? v.map(String) : v == null || v === '' ? [] : [String(v)])

// "2026-06-15T13:05:00.000+02:00": the home's own clock, so never through Date.
export const clock = (time: string) => time.slice(11, 19)
export const day = (time: string) => {
  const [y, m, d] = time.slice(0, 10).split('-').map(Number)
  return new Intl.DateTimeFormat(t.locale, { weekday: 'short', day: 'numeric', month: 'long', timeZone: 'UTC' })
    .format(new Date(Date.UTC(y, m - 1, d)))
}

export const words = (action: string) => {
  const verb = action.split('.')[1]
  return t.actions[verb] ?? verb.replaceAll('_', ' ')
}

export function title(e: Event, name: (id: string) => string): string {
  switch (e.kind) {
    case 'state':
      if (e.new === LOST) return t.isLost(name(e.entity_id))
      if (e.old === LOST) return t.isBack(name(e.entity_id), String(e.new))
      return t.pair(name(e.entity_id), String(e.new))
    case 'automation': return e.name
    case 'log': return e.text
    case 'call': {
      const targets = listed(e.data.entity_id ?? e.data.area_id)
      const shown = targets.length > 3 ? t.manyDevices(targets.length) : targets.map(name).join(', ')
      if (shown) return t.pair(words(e.action), shown)
      const said = e.data.title ?? e.data.message ?? e.data.topic
      const what = e.action.startsWith('notify') || e.action.startsWith('persistent') ? t.notify : e.action
      return said ? t.pair(what, String(said)) : what
    }
  }
}

// Actions on the config's own bookkeeping say little about the house.
const INNER = /^(script|logbook|input_\w+|timer|counter|homeassistant)\./
export const isEffect = (e: Event) => e.kind === 'call' && !INNER.test(e.action)

export function chain(events: Event[], n: number): Event[] {
  const found: Event[] = []
  for (let at: number | undefined = n; at !== undefined && events[at]; at = events[at].cause) found.unshift(events[at])
  return found
}

export function family(events: Event[], n: number): Set<number> {
  const root = chain(events, n)[0]?.n
  const found = new Set<number>()
  for (const e of events) if (e.n === root || (e.cause !== undefined && found.has(e.cause))) found.add(e.n)
  return found
}

/** What to show: effects, the automations behind them, what the tester did, and errors. */
export function worthShowing(events: Event[], from: number, devices: Set<string>): Event[] {
  const useful = new Set<number>()
  for (const e of events) {
    if (!isEffect(e)) continue
    for (const c of chain(events, e.n)) useful.add(c.n)
  }
  return events.slice(from).filter((e) =>
    isEffect(e) || (e.kind === 'automation' && useful.has(e.n)) || (e.kind === 'log' && e.level !== 'warning')
    || (e.kind === 'state' && e.cause === undefined && devices.has(e.entity_id)))
}

export function statesAt(events: Event[], until: number): Map<string, string | null> {
  const found = new Map<string, string | null>()
  for (let i = 0; i < until && i < events.length; i++) {
    const e = events[i]
    if (e.kind === 'state') found.set(e.entity_id, e.new)
  }
  return found
}

export const seconds = (a: string, b: string) => Math.round((Date.parse(b) - Date.parse(a)) / 1000)
export function duration(s: number): string {
  const parts = [[86400, 'd'], [3600, 'h'], [60, 'min'], [1, 's']] as const
  let rest = s, text = ''
  for (const [size, unit] of parts) {
    if (rest >= size) { text += `${Math.floor(rest / size)}${unit}`; rest %= size }
  }
  return text || '0s'
}

/** Steps as a person would write them: waits added up, repeated settings of the same moment merged. */
export function record(steps: Step[], next: Step): Step[] {
  const last = steps.at(-1)
  if (last && 'wait' in last && 'wait' in next) {
    return [...steps.slice(0, -1), { wait: duration(toSeconds(last.wait as string) + toSeconds(next.wait as string)) }]
  }
  if (last && 'set' in last && 'set' in next) return [...steps.slice(0, -1), { set: { ...(last.set as object), ...(next.set as object) } }]
  if (last && 'expect' in last && 'expect' in next) return [...steps.slice(0, -1), { expect: { ...(last.expect as object), ...(next.expect as object) } }]
  return [...steps, next]
}
export function toSeconds(text: string): number {
  const size: Record<string, number> = { d: 86400, h: 3600, min: 60, s: 1 }
  return [...text.matchAll(/([\d.]+)(min|[dhs])/g)].reduce((sum, [, n, u]) => sum + Number(n) * size[u], 0)
}
export const typed = (text: string): string | number => (text.trim() !== '' && !Number.isNaN(Number(text)) ? Number(text) : text)
