// The language of the page: the one chosen here before, else the browser's, else English.
import { en, type Rule, type Texts } from './lang/en'
import { fr } from './lang/fr'

export const LANGUAGES = { en, fr } satisfies Record<string, Texts>
export type Language = keyof typeof LANGUAGES
const KEY = 'crashtest-language'

export function pick(wanted: readonly (string | null | undefined)[]): Language {
  for (const tag of wanted) {
    const short = tag?.toLowerCase().split('-')[0]
    if (short && Object.hasOwn(LANGUAGES, short)) return short as Language
  }
  return 'en'
}

/** The texts, now. Read it while drawing, and never keep it: `speak` changes it. */
export let t: Texts = en
export function speak(language: Language) {
  t = LANGUAGES[language]
  if (typeof document !== 'undefined') document.documentElement.lang = language
}

// A report opened from a folder may have no storage.
const stored = () => { try { return localStorage.getItem(KEY) } catch { return null } }
export const preferred = () => pick([stored(), ...navigator.languages])
export const remember = (language: Language) => { try { localStorage.setItem(KEY, language) } catch { /* for this page only */ } }

function put(text: string, rules: Rule[]): string {
  const rule = rules.find(([said]) => said.test(text))
  return rule ? text.replace(rule[0], rule[1]) : text
}
/** What the engine wrote, in this language when it is known. Home Assistant's own errors stay as they are. */
export const heard = (text: string) => put(text, t.engine)
export const verdict = (text: string) => put(text, t.verdicts)
export const trigger = (text: string) => put(text, t.triggers)
