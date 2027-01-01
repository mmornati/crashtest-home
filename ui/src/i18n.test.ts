import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { heard, LANGUAGES, pick, speak, trigger, verdict } from './i18n'
import { day, say, title } from './model'
// What the engine really writes: a sentence changed there must be changed here too.
import check from '../../src/crashtest/check.py?raw'
import scenario from '../../src/crashtest/scenario.py?raw'

const plain = (text: string) => text.replaceAll('\u00a0', ' ')
beforeEach(() => speak('fr'))
afterEach(() => speak('en'))

describe('languages', () => {
  it('takes the first one it knows', () => {
    expect(pick([null, 'de-DE', 'fr-CA', 'en'])).toBe('fr')
    expect(pick(['constructor', 'de'])).toBe('en')
    expect(pick([])).toBe('en')
  })
  it('says steps and events in French', () => {
    const name = (id: string) => id
    expect(plain(say({ expect: { 'switch.a': 'on' } }, name))).toBe('Attendu : switch.a à on')
    expect(title({ n: 0, time: '', kind: 'call', action: 'notify.me', data: {} }, name)).toBe('notification')
    const call = { n: 0, time: '', kind: 'call', data: { entity_id: 'a.b' } } as const
    expect(plain(title({ ...call, action: 'light.turn_on' }, name))).toBe('activer : a.b')
    expect(plain(title({ ...call, action: 'vacuum.clean_spot' }, name))).toBe('clean spot : a.b')
    expect(day('2026-06-15T00:00:00')).toContain('juin')
  })
  it('leaves an error of Home Assistant as it is', () => {
    expect(heard("TypeError: 'x' is not a number")).toBe("TypeError: 'x' is not a number")
  })
  it('keeps a template whole', () => {
    expect(verdict('{{ x is defined }} is True')).toBe('{{ x is defined }} vaut True')
  })
})

describe.each(Object.keys(LANGUAGES).filter((l) => l !== 'en') as (keyof typeof LANGUAGES)[])('the engine in %s', (language) => {
  beforeEach(() => speak(language))
  it.each([
    [check, 'this action does not exist', 'this action does not exist'],
    [check, 'no such entity, or it is disabled', 'no such entity, or it is disabled'],
    [check, 'refused, without a reason', 'refused, without a reason'],
    [check, "was {s['before']}, stays {s['after']} after {loss['entity_id']} was lost and came back", 'was on, stays off after sensor.a was lost and came back'],
    [check, ' and {len(ids) - 3} more', 'sensor.a, sensor.b, sensor.c and 2 more'],
    [check, "scenario: {loss['situation']}", 'scenario: Cellar'],
    [check, 'starting the home', 'starting the home'],
    [check, 'playing {len(plays)} scenarios', 'playing 4 scenarios'],
    [check, 'losing {len(devices)} devices, one at a time', 'losing 12 devices, one at a time'],
    [check, 'finishing a whole day with every device in its place', 'finishing a whole day with every device in its place'],
  ])('knows what check.py says (%#)', (source, written, said) => {
    expect(source).toContain(written)
    expect(heard(said)).not.toBe(said)
  })
  it.each([
    ['{e} is {plain(want)}', 'switch.a is on'],
    ["called {want['times']} time(s): {want['action']}", 'called 2 time(s): light.turn_on'],
    ["'called' if expected else 'not called'", 'called: light.turn_on'],
    ["'called' if expected else 'not called'", 'not called: light.turn_on'],
    ['{len(calls)} call(s)', '0 call(s)'],
    ['"missing" if state is None', 'missing'],
  ])('knows what scenario.py says: %s', (written, said) => {
    expect(scenario).toContain(written)
    expect(verdict(said)).not.toBe(said)
  })
  it('knows what starts an automation', () => {
    for (const said of ['state of sensor.a', 'numeric state of sensor.a', 'time pattern', 'time', 'sun event sunset']) expect(trigger(said)).not.toBe(said)
  })
})
