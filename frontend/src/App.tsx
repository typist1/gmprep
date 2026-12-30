// First, so the css of each page can change what these say.
import './App.css'
import './components/board.css'
import { useCallback, useLayoutEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react'
import { AnalysisBar } from './features/games/AnalysisBar'
import type { GameFilters } from './features/games/api'
import { filtersFrom, listLink } from './features/games/filters'
import { GameList } from './features/games/GameList'
import type { ImportResult } from './features/importing/api'
import { ImportDialog } from './features/importing/ImportDialog'
import { useSync } from './features/importing/useSync'
import { OpponentNotes } from './features/opponents/OpponentNotes'
import { ReviewPage } from './features/review/ReviewPage'
import { MENU, PAGES } from './pages'

function subscribe(onChange: () => void) {
  window.addEventListener('hashchange', onChange)
  return () => window.removeEventListener('hashchange', onChange)
}

/** 'list', a name in PAGES, or the game id in an address like #/games/123. */
function currentPage(): string {
  const name = /^#\/([a-z]+)/.exec(location.hash)?.[1] ?? ''
  if (Object.hasOwn(PAGES, name)) return name
  return /^#\/games\/(\d+)/.exec(location.hash)?.[1] ?? 'list'
}

let listAt = '#/'

/** The list's address with its filters, kept while another page is open. */
function listAddress(): string {
  if (currentPage() === 'list') listAt = location.hash || '#/'
  return listAt
}

function filterList(filters: GameFilters) {
  listAt = listLink(filters)
  // A search can still be on its way when a game is opened. Its address has to stay.
  if (currentPage() === 'list') history.replaceState(null, '', listAt)
  window.dispatchEvent(new HashChangeEvent('hashchange')) // replaceState tells nobody
}

function App() {
  const page = useSyncExternalStore(subscribe, currentPage)
  const listHash = useSyncExternalStore(subscribe, listAddress)
  const filters = useMemo(() => filtersFrom(listHash), [listHash])
  const [imports, setImports] = useState(0)
  const [progress, setProgress] = useState(0)
  const [reviews, setReviews] = useState(0)
  const [importing, setImporting] = useState('')
  const [result, setResult] = useState<ImportResult | null>(null)
  const sync = useSync()
  const dialog = useRef<HTMLDialogElement>(null)
  const listScroll = useRef({ address: '#/', top: 0 })
  const onList = page === 'list'
  const shown = Object.hasOwn(PAGES, page) ? PAGES[page] : null
  const menu = shown?.menu ?? 'Games'

  useLayoutEffect(() => {
    if (!onList) {
      window.scrollTo(0, 0)
      return
    }
    // Another address has other games, so an old place in the list means nothing there.
    const { address, top } = listScroll.current
    window.scrollTo(0, address === listAddress() ? top : 0)
    const remember = () => {
      if (currentPage() === 'list') {
        listScroll.current = { address: listAddress(), top: window.scrollY }
      }
    }
    window.addEventListener('scroll', remember)
    return () => window.removeEventListener('scroll', remember)
  }, [onList])

  function importStarted() {
    setResult(null)
    sync.clearNote()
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
        <a className="logo" href={listHash}>
          <img src="/favicon.svg" alt="" width={24} height={24} />
          <strong>gmPrep</strong>
        </a>
        <nav>
          {MENU.map(({ name, to }) => {
            const open = page === (to || 'list')
            return (
              <a
                key={name}
                href={to ? `#/${to}` : listHash}
                aria-current={open ? 'page' : menu === name ? 'true' : undefined}
                // Already there: following it would swap the puzzle being solved.
                onClick={(event) => open && event.preventDefault()}
              >
                {name}
              </a>
            )
          })}
        </nav>
        <div id="header-note" />
      </header>
      {/* The list stays mounted, so opening a game doesn't lose a running import. */}
      <main className="page" hidden={!onList}>
        <div className="page-top">
          <h1>Games</h1>
          <a className="notes-link" href="#/notes">
            Your notes
          </a>
          <button type="button" className="go" onClick={openImport}>
            Import games
          </button>
        </div>
        <AnalysisBar
          key={`analysis-${imports}-${sync.arrivals}`}
          importing={importing || sync.running}
          onProgress={setProgress}
        />
        {result?.error && <p className="error" role="alert">{result.error}</p>}
        {result?.summary && <p className="import-result" role="status">{result.summary}</p>}
        {sync.note.found && <p className="sync-note" role="status">{sync.note.found}</p>}
        {sync.note.problem && <p className="sync-note hint">{sync.note.problem}</p>}
        <GameList
          key={`games-${imports}`}
          progress={`${progress} ${reviews} ${sync.arrivals}`}
          filters={filters}
          onFilter={filterList}
          onImport={openImport}
        />
        <ImportDialog
          ref={dialog}
          onStart={importStarted}
          onImported={imported}
          onProgress={setImporting}
        />
      </main>
      {shown && <shown.component />}
      {!onList && !shown && <ReviewPage key={page} id={Number(page)} onReviewed={countReview} />}
      <OpponentNotes />
    </>
  )
}

export default App
