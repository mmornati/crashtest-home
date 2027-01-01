import '@fontsource/barlow-semi-condensed/latin-500.css'
import '@fontsource/barlow-semi-condensed/latin-600.css'
import '@fontsource/barlow-semi-condensed/latin-700.css'
import { useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Analysis, Analyse } from './Analysis'
import type { Opened } from './api'
import { LANGUAGES, preferred, remember, speak, t, type Language } from './i18n'
import { LiveHome } from './Live'
import { Marker } from './Marker'
import type { Checkup, Run } from './model'
import { Report, Scenarios } from './Runs'
import './style.css'

type Data = { runs: Run[]; ha_version: string; check?: Checkup | null } | null

/** The report holds its runs in the page, compressed. The live interface holds nothing. */
async function read(): Promise<Data> {
  const text = document.getElementById('crashtest-data')?.textContent?.trim()
  if (!text) return null
  const bytes = Uint8Array.from(atob(text), (c) => c.charCodeAt(0))
  return JSON.parse(await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).text())
}

function App({ data }: { data: Data }) {
  const [tab, setTab] = useState<'live' | 'scenarios' | 'analysis'>('live')
  const [language, setLanguage] = useState<Language>(preferred)
  speak(language)
  const [opened, setOpened] = useState<Opened | null>(null)
  return (
    <>
      <header className="top">
        <Marker look="active" size={30} />
        <span className="brand">CrashTest Home</span>
        {data ? <span className="about">Home Assistant {data.ha_version}</span> : (
          <nav aria-label={t.pages}>
            <button type="button" aria-current={tab === 'live'} onClick={() => setTab('live')}>{t.live}</button>
            <button type="button" aria-current={tab === 'scenarios'} onClick={() => setTab('scenarios')}>{t.scenarios}</button>
            <button type="button" aria-current={tab === 'analysis'} onClick={() => setTab('analysis')}>{t.analysis}</button>
          </nav>
        )}
        <select className="language" value={language} aria-label={t.language}
          onChange={(e) => { const chosen = e.target.value as Language; remember(chosen); setLanguage(chosen) }}>
          {Object.entries(LANGUAGES).map(([code, { name }]) => <option key={code} value={code} lang={code}>{name}</option>)}
        </select>
      </header>
      {data?.check ? <Analysis check={data.check} /> : data ? <Report runs={data.runs} /> : (
        <>
          <div hidden={tab !== 'live'}><LiveHome opened={opened} /></div>
          {tab === 'scenarios' && <Scenarios onOpen={(o) => { setOpened({ ...o }); setTab('live') }} />}
          {tab === 'analysis' && <Analyse />}
        </>
      )}
    </>
  )
}
void read().then((data) => createRoot(document.getElementById('root')!).render(<App data={data} />))
