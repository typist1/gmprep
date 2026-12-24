import { useState } from 'react'
import './App.css'
import { AnalysisBar } from './components/AnalysisBar'
import { GameList } from './components/GameList'
import { ImportForm } from './components/ImportForm'
import { PgnImport } from './components/PgnImport'

function App() {
  const [tab, setTab] = useState<'username' | 'pgn'>('username')
  const [imports, setImports] = useState(0)
  const [progress, setProgress] = useState(0)
  const refresh = () => setImports((count) => count + 1)

  return (
    <main>
      <h1>gmPrep</h1>
      <section>
        <h2>Import games</h2>
        <div className="switch tabs" role="group" aria-label="Import method">
          <button type="button" aria-pressed={tab === 'username'} onClick={() => setTab('username')}>
            By username
          </button>
          <button type="button" aria-pressed={tab === 'pgn'} onClick={() => setTab('pgn')}>
            Paste PGN
          </button>
        </div>
        {/* Both stay mounted so switching tabs doesn't lose a running import. */}
        <div hidden={tab !== 'username'}>
          <ImportForm onImported={refresh} />
        </div>
        <div hidden={tab !== 'pgn'}>
          <PgnImport onImported={refresh} />
        </div>
      </section>
      <AnalysisBar key={`analysis-${imports}`} onProgress={setProgress} />
      <GameList key={`games-${imports}`} progress={progress} />
    </main>
  )
}

export default App
