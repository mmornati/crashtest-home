import { describe, expect, it } from 'vitest'
import { chain, clock, duration, family, look, record, say, statesAt, title, toSeconds, worthShowing, type Event } from './model'

const t = '2026-06-15T13:05:00.000+02:00'
const events: Event[] = [
  { n: 0, time: t, kind: 'state', entity_id: 'sensor.meter', old: '5', new: 'unavailable' },
  { n: 1, time: t, kind: 'automation', entity_id: 'automation.a', name: 'Stop', trigger: 'state', cause: 0 },
  { n: 2, time: t, kind: 'call', action: 'switch.turn_off', data: { entity_id: ['switch.p'] }, cause: 1 },
  { n: 3, time: t, kind: 'automation', entity_id: 'automation.b', name: 'Tick', trigger: 'time' },
  { n: 4, time: t, kind: 'call', action: 'input_number.set_value', data: { entity_id: 'input_number.x' }, cause: 3 },
  { n: 5, time: t, kind: 'state', entity_id: 'switch.p', old: 'on', new: 'off', cause: 1 },
]

describe('reading a run', () => {
  it('follows the causes back to the sensor', () => {
    expect(chain(events, 2).map((e) => e.n)).toEqual([0, 1, 2])
    expect([...family(events, 5)]).toEqual([0, 1, 2, 5])
  })
  it('keeps effects and what led to them, not the bookkeeping', () => {
    expect(worthShowing(events, 0, new Set(['sensor.meter', 'switch.p'])).map((e) => e.n)).toEqual([0, 1, 2])
  })
  it('knows the state at any moment', () => {
    expect(statesAt(events, 1).get('sensor.meter')).toBe('unavailable')
    expect(statesAt(events, 5).has('switch.p')).toBe(false)
  })
  it('speaks plainly', () => {
    expect(title(events[0], () => 'Meter')).toBe('Meter is lost')
    expect(title(events[2], () => 'Pump')).toBe('turn off: Pump')
    expect(clock(t)).toBe('13:05:00')
    expect([look('on'), look('off'), look('21.5'), look('unavailable')]).toEqual(['active', 'rest', 'value', 'lost'])
  })
})

describe('recording', () => {
  it('says each step in words', () => {
    const name = (id: string) => id.split('.')[1]
    expect([{ set: { 'switch.a': true, 'sensor.b': 3 } }, { lose: { network: 'mqtt' } }, { freeze: 'sensor.b' }, { wait: '1h' },
      { expect_called: { action: 'switch.turn_on', entity_id: 'switch.a' } }, { forget_calls: true }].map((s) => say(s, name))).toEqual([
      'a becomes on, b becomes 3', 'Lose everything on mqtt', 'Freeze b', 'Wait 1h', 'Expect the action switch.turn_on, a', 'forget calls: true'])
  })
  it('writes durations and reads them back', () => {
    for (const s of [0, 45, 600, 5400, 90061]) expect(toSeconds(duration(s))).toBe(s)
  })
  it('merges what belongs together', () => {
    let steps = record([], { wait: '10min' })
    steps = record(steps, { wait: '50min' })
    steps = record(steps, { set: { a: 1 } })
    steps = record(steps, { set: { b: 2 } })
    steps = record(steps, { lose: 'a' })
    expect(steps).toEqual([{ wait: '1h' }, { set: { a: 1, b: 2 } }, { lose: 'a' }])
  })
})
