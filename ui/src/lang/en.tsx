import type { ReactNode } from 'react'

/** What the engine says is English, as in CI. Each rule turns one of its sentences into this language. */
export type Rule = [said: RegExp, here: string]
const s = (n: number) => (n === 1 ? '' : 's')

/** Every text of the interface. Another language is a copy of this file, and one line in `i18n.ts`. */
export const en = {
  name: 'English', locale: 'en-GB', language: 'Language',
  engine: [] as Rule[], verdicts: [] as Rule[], triggers: [] as Rule[],
  /** Actions to call by another name than their own: `turn_on` is already English. */
  actions: {} as Record<string, string>,

  pages: 'Pages', live: 'Live', scenarios: 'Scenarios', analysis: 'Analysis',
  lost: 'lost', frozenState: 'frozen, ', on: 'on', off: 'off',
  more: (n: number) => ` and ${n} more`,
  showAll: (n: number) => `Show all ${n}`,

  // Steps of a scenario
  everythingOn: (network: string) => `everything on ${network}`,
  manyDevices: (n: number) => `${n} devices`,
  becomes: 'becomes', toBe: 'to be',
  sayLose: (what: string) => `Lose ${what}`, sayRestore: (what: string) => `Bring back ${what}`,
  sayFreeze: (what: string) => `Freeze ${what}`, sayUnfreeze: (what: string) => `Unfreeze ${what}`,
  sayWait: (what: string) => `Wait ${what}`, sayUntil: (what: string) => `Wait until ${what}`,
  sayExpect: (what: string) => `Expect ${what}`, sayCalled: (what: string) => `Expect the action ${what}`,
  sayNotCalled: (what: string) => `Expect no action ${what}`,

  // What happened
  isLost: (name: string) => `${name} is lost`,
  isBack: (name: string, state: string) => `${name} is back, ${state}`,
  pair: (what: string, value: string) => `${what}: ${value}`,
  notify: 'notify',
  happened: 'What happened', everyEvent: 'Show every event',
  nothingYet: 'Nothing yet. Pick a device and change it, or let time pass: what your automations do shows up here.',
  lastOf: (n: number, all: number) => `The last ${n} of ${all}.`,
  asExpected: (what: string) => `As expected: ${what}`,
  notAsExpected: (what: string, got: string) => `Not as expected: ${what}, got ${got}`,
  why: 'Why', triggeredBy: (what: string) => ` triggered by ${what}`,
  byItself: (what: string) => `Started by itself: ${what}.`, startsHere: 'This is where it starts.',
  then: (before: string, after: string) => `${before} then ${after}`,

  // The devices
  kinds: {
    sensor: 'Sensors', binary_sensor: 'Detectors', switch: 'Switches', light: 'Lights', cover: 'Covers', climate: 'Climate',
    person: 'People', calendar: 'Calendars', input_boolean: 'Settings', input_number: 'Settings', input_select: 'Settings',
    input_datetime: 'Settings', input_text: 'Settings', number: 'Device settings', select: 'Device settings',
  } as Record<string, string>,
  settings: 'Settings', computed: 'Worked out by your config', noRoom: 'No room', others: 'Others',
  house: 'House', find: 'Find a device', onlyUsed: 'Only what my config uses',
  spare: (n: number) => `(${n} others can be searched)`,
  notFound: (query: string) => `Nothing here is called “${query}”. Try part of its id, such as sensor.`,

  // One device
  frozen: (state: string) => `Frozen: it keeps saying ${state}, whatever happens.`,
  computedHint: 'Your config works this one out. Change the devices it reads.',
  setTo: (state: string) => `Set ${state}`, set: 'Set', less: 'Less', plus: 'More',
  newValue: (name: string) => `New value of ${name}`,
  lose: 'Lose it', restore: 'Bring it back', freeze: 'Freeze it', unfreeze: 'Unfreeze it',
  iExpect: 'At this moment I expect', check: 'Check',
  usedIn: (n: number) => `Used in ${n} place${s(n)}`,

  // Live
  realTime: 'Real time', perSecond: (min: number) => `${min} min per second`,
  stopped: <>The simulation has stopped. Start <code>crashtest ui</code> again, then reload this page.</> as ReactNode,
  starting: 'Starting Home Assistant with your config…',
  notStarted: (why: string) => `Your home did not start: ${why}`,
  pause: 'Pause', play: 'Play', speed: 'Speed', nextAction: 'Next action', startOver: 'Start over', dismiss: 'Dismiss',
  refuses: (n: number, which: string) => `Home Assistant refuses ${n} of your automations: ${which}`,
  noValue: (n: number): ReactNode => <>{n} devices have no value yet. <code>crashtest import</code> reads the real ones from your Home Assistant.</>,
  pick: 'Pick a device to change it, or to make it disappear.',
  network: 'Network', used: (n: number) => `${n} used`, loseNetwork: 'Lose the network', restoreNetwork: 'Bring the network back',

  // Recording
  newScenario: 'New scenario', recording: 'Scenario being recorded',
  changing: (file: string, n: number) => `Changing ${file}, ${n} step${s(n)}`,
  soFar: (n: number) => `Your scenario so far, ${n} step${s(n)}`,
  showYaml: 'Show the YAML', hideYaml: 'Hide the YAML', remove: 'Remove', removeStep: (step: string) => `Remove: ${step}`,
  example: 'The sensor dies, the heater stops', scenarioName: 'Name of the scenario', save: 'Save scenario',
  unchecked: 'Nothing is checked yet. Pick a device and say what you expect of it.',
  saved: (file: string) => `Saved in ${file}. Your CI can play it now.`,
  savedApart: (file: string, old: string) => `Saved in ${file}. ${old} holds other scenarios or notes, so it was left as it is.`,

  // Scenarios and the report
  moment: 'Moment', showStill: (n: number) => `Show the ${n} others, which did not move`,
  someFailed: (n: number, all: number) => `${n} of ${all} scenarios failed`,
  allPassed: (all: number) => `All ${all} scenarios passed`,
  reading: 'Reading your scenarios…',
  noScenario: <>No scenario yet. Break something in Live, say what you expect, and save it. To save, start with <code>crashtest ui … --scenarios my-scenarios/</code>.</> as ReactNode,
  playAll: 'Play them all', playOne: 'Play it', playAgain: 'Play it again', playing: 'Playing…',
  unreadable: (why: string) => `This file cannot be read: ${why}`,
  loseEach: 'Lose each device in turn', openLive: 'Open it in Live',
  losing: 'Losing each device of this scenario for five minutes, then waiting half an hour…',
  nothingToLose: 'This scenario touches no device, so there is nothing to lose.',
  lossesLabel: 'What each loss does',
  without: (id: ReactNode): ReactNode => <>Without {id}</>, inSituation: (what: string) => `, in “${what}”`,
  stuck: (id: ReactNode, before: string, after: string): ReactNode => <>{id} was {before}. It stays {after}, even once the device is back.</>,
  breaks: (what: string) => `Breaks: ${what}`, nothingChanges: 'Nothing changes.',

  // Analysis
  groups: {
    scenario: ['Scenarios that fail', 'Your home does not do what you wrote down.'],
    refused: ['Refused by Home Assistant', 'These never run.'],
    action: ['Actions that do not exist', 'The automation stops there.'],
    missing: ['Entities that do not exist', 'Renamed, removed or disabled. What reads them gets nothing.'],
    error: ['Errors on an ordinary day', 'Every device is in its place, and still something fails. A device without a value yet counts, as after a restart.'],
    breaks: ['Breaks when a device is lost', 'Each device was lost for two minutes.'],
    stuck: ['Never recovers after a loss', 'The device came back. This did not.'],
  } as Record<string, [title: string, help: string]>,
  score: (broken: number, risks: number) => `${broken} broken, ${risks} at risk`,
  allGood: 'Nothing broken, nothing at risk',
  facts: (automations: number, scripts: number, devices: number) => `${automations} automations, ${scripts} scripts and the ${devices} devices they use, each lost in turn.`,
  guessed: <>Your devices were guessed from the config, so missing entities cannot be found. Add <code>crashtest/devices.json</code>, made by <code>crashtest import</code>.</> as ReactNode,
  assumed: (n: number, all: number) => `${n} of ${all} entities had no value: they start from a plausible one (20 °C, 0 W, closed).`,
  readReal: <> <code>crashtest import</code> reads the real ones.</> as ReactNode,
  unknown: (n: number) => `${n} of these devices still had no value: losing them says little.`,
  cover: 'What your scenarios cover', noneYet: 'No scenario yet: nothing says what your home should do.',
  covered: (passed: number, total: number, played: number, all: number) => `${passed} of ${total} scenarios passed. They make ${played} of ${all} automations run.`,
  never: (n: number) => `${n} automations that no scenario makes run`,
  whenLost: 'What your home does when a device is lost',
  silent: (n: number) => `${n} devices can go without any reaction. These cannot:`,
  where: (list: string) => `In ${list}`,
  analyse: 'Analyse my home', analyseAgain: 'Analyse it again', now: (doing: string) => `Now ${doing}…`,
  about: 'Looks for what is broken, then loses each device that your config uses, one at a time. It also plays your scenarios. A few minutes on a big home.',
}
export type Texts = typeof en
