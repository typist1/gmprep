import { useCallback, useLayoutEffect, useRef, useState, useSyncExternalStore } from 'react'
import './App.css'
import { AnalysisBar } from './components/AnalysisBar'
import type { GameFilters, ImportResult } from './api'
import { GameList } from './components/GameList'
import { ImportDialog } from './components/ImportDialog'
import { InsightsPage } from './insights/InsightsPage'
import { OpeningsPage } from './openings/OpeningsPage'
import { PuzzlePage } from './puzzles/PuzzlePage'
import { ReviewPage } from './review/ReviewPage'

function subscribe(onChange: () => void) {
  window.addEventListener('hashchange', onChange)
  return () => window.removeEventListener('hashchange', onChange)
}

const PAGES = ['puzzles', 'insights', 'openings']

/** 'list', one of PAGES, or the game id in an address like #/games/123. */
function currentPage(): string {
  const name = /^#\/([a-z]+)/.exec(location.hash)?.[1] ?? ''
  if (PAGES.includes(name)) return name
  return /^#\/games\/(\d+)/.exec(location.hash)?.[1] ?? 'list'
}

function App() {
  const page = useSyncExternalStore(subscribe, currentPage)
  const [imports, setImports] = useState(0)
  const [progress, setProgress] = useState(0)
  const [reviews, setReviews] = useState(0)
  const [filters, setFilters] = useState<GameFilters>({ timeClass: null, result: null })
  const [importing, setImporting] = useState('')
  const [result, setResult] = useState<ImportResult | null>(null)
  const [puzzlesLeft, setPuzzlesLeft] = useState('')
  const dialog = useRef<HTMLDialogElement>(null)
  const listScroll = useRef(0)
  const onList = page === 'list'
  const onPuzzles = page === 'puzzles'

  useLayoutEffect(() => {
    if (!onList) {
      window.scrollTo(0, 0)
      return
    }
    window.scrollTo(0, listScroll.current)
    const remember = () => {
      if (currentPage() === 'list') listScroll.current = window.scrollY
    }
    window.addEventListener('scroll', remember)
    return () => window.removeEventListener('scroll', remember)
  }, [onList])

  function importStarted() {
    setResult(null)
    dialog.current?.close()
  }

  function imported(latest?: ImportResult) {
    if (latest) setResult(latest)
    setImports((count) => count + 1)
  }

  const countReview = useCallback(() => setReviews((count) => count + 1), [])
  const openImport = () => dialog.current?.showModal()

  return (
    <>
      <header>
        <a href="#/">
          <strong>gmPrep</strong>
        </a>
        <nav>
          <a href="#/" aria-current={onList ? 'page' : PAGES.includes(page) ? undefined : 'true'}>
            Games
          </a>
          <a
            href="#/puzzles"
            aria-current={onPuzzles ? 'page' : undefined}
            // Already there: following it would swap the puzzle being solved.
            onClick={(event) => onPuzzles && event.preventDefault()}
          >
            Puzzles
          </a>
          <a href="#/insights" aria-current={page === 'insights' ? 'page' : undefined}>
            Insights
          </a>
          <a href="#/openings" aria-current={page === 'openings' ? 'page' : undefined}>
            Openings
          </a>
        </nav>
        {onPuzzles && <small className="puzzles-left">{puzzlesLeft}</small>}
      </header>
      {/* The list stays mounted, so opening a game doesn't lose a running import. */}
      <main className="page" hidden={!onList}>
        <div className="page-top">
          <h1>Games</h1>
          <button type="button" className="go" onClick={openImport}>
            Import games
          </button>
        </div>
        <AnalysisBar key={`analysis-${imports}`} importing={importing} onProgress={setProgress} />
        {result?.error && <p className="error" role="alert">{result.error}</p>}
        {result?.summary && <p className="import-result" role="status">{result.summary}</p>}
        <GameList
          key={`games-${imports}`}
          progress={`${progress} ${reviews}`}
          filters={filters}
          onFilter={setFilters}
          onImport={openImport}
        />
        <ImportDialog
          ref={dialog}
          onStart={importStarted}
          onImported={imported}
          onProgress={setImporting}
        />
      </main>
      {onPuzzles && <PuzzlePage onCount={setPuzzlesLeft} />}
      {page === 'insights' && <InsightsPage />}
      {page === 'openings' && <OpeningsPage />}
      {!onList && !PAGES.includes(page) && <ReviewPage key={page} id={Number(page)} onReviewed={countReview} />}
    </>
  )
}

export default App
