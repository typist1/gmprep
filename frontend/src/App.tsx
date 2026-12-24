import { useCallback, useLayoutEffect, useRef, useState, useSyncExternalStore } from 'react'
import './App.css'
import { AnalysisBar } from './components/AnalysisBar'
import type { GameFilters } from './api'
import { GameList } from './components/GameList'
import { ImportDialog } from './components/ImportDialog'
import { PuzzlePage } from './puzzles/PuzzlePage'
import { ReviewPage } from './review/ReviewPage'

function subscribe(onChange: () => void) {
  window.addEventListener('hashchange', onChange)
  return () => window.removeEventListener('hashchange', onChange)
}

/** 'list', 'puzzles', or the game id in an address like #/games/123. */
function currentPage(): string {
  if (location.hash.startsWith('#/puzzles')) return 'puzzles'
  return /^#\/games\/(\d+)/.exec(location.hash)?.[1] ?? 'list'
}

function App() {
  const page = useSyncExternalStore(subscribe, currentPage)
  const [imports, setImports] = useState(0)
  const [progress, setProgress] = useState(0)
  const [reviews, setReviews] = useState(0)
  const [filters, setFilters] = useState<GameFilters>({ timeClass: null, result: null })
  const [importing, setImporting] = useState('')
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

  const refresh = () => setImports((count) => count + 1)
  const countReview = useCallback(() => setReviews((count) => count + 1), [])
  const openImport = () => dialog.current?.showModal()

  return (
    <>
      <header>
        <a href="#/">
          <strong>gmPrep</strong>
        </a>
        <nav>
          <a href="#/" aria-current={onList ? 'page' : onPuzzles ? undefined : 'true'}>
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
        <GameList
          key={`games-${imports}`}
          progress={`${progress} ${reviews}`}
          filters={filters}
          onFilter={setFilters}
          onImport={openImport}
        />
        <ImportDialog ref={dialog} onImported={refresh} onProgress={setImporting} />
      </main>
      {onPuzzles && <PuzzlePage onCount={setPuzzlesLeft} />}
      {!onList && !onPuzzles && <ReviewPage key={page} id={Number(page)} onReviewed={countReview} />}
    </>
  )
}

export default App
