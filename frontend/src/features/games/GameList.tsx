import { useEffect, useRef, useState } from 'react'
import { Check } from 'lucide-react'
import { messageOf, outcome, shortDate } from '../../lib/format'
import { getGames } from './api'
import type { Game, GameFilters, GamePage } from './api'
import { isFiltered, NO_FILTERS, TYPES } from './filters'
import { SearchBox } from './SearchBox'
import './games.css'

const RESULTS = [
  { value: '', name: 'Any result' },
  { value: 'won', name: 'Won' },
  { value: 'lost', name: 'Lost' },
  { value: 'lost-on-time', name: 'Lost on time' },
  { value: 'draw', name: 'Draw' },
] as const
const MOST = 200 // rows the server sends at a time

function timeControl(game: Game): string | undefined {
  if (game.base_time === null) return undefined
  const base = game.base_time < 60 ? `${game.base_time}s` : `${+(game.base_time / 60).toFixed(1)}`
  return `${base}+${game.increment ?? 0}`
}

function Counts({ game }: { game: Game }) {
  if (game.status === 'pending') return <span className="counts muted">Waiting</span>
  if (game.status === 'failed') return <span className="counts muted">Failed</span>
  const counts = [
    { name: 'blunder', count: game.blunders, symbol: '??' },
    { name: 'mistake', count: game.mistakes, symbol: '?' },
    { name: 'inaccuracy', count: game.inaccuracies, symbol: '?!' },
  ].filter(({ count }) => count > 0)
  if (counts.length === 0) return <span className="counts muted">None</span>
  return (
    <span className="counts">
      {counts.map(({ name, count, symbol }) => (
        <span key={name} title={name}>
          {count} <b className={`text-${name}`}>{symbol}</b>
        </span>
      ))}
    </span>
  )
}

function Row({ game }: { game: Game }) {
  const theirs = game.color === 'white' ? 'black' : 'white'
  const accuracy = game[`${game.color}_accuracy`]
  return (
    <a className="game-row" href={`#/games/${game.id}`}>
      <span
        className={`side ${game.color}`}
        role="img"
        aria-label={`You played ${game.color}`}
        title={`You played ${game.color}`}
      />
      <span className="opponent">{game[theirs] ?? 'Unknown'}</span>
      <span className="rating">{game[`${theirs}_rating`] ?? '–'}</span>
      <span className="result">{outcome(game)}</span>
      <span className="opening">{game.opening_name ?? game.opening_code ?? 'Unknown'}</span>
      <span className="type" title={timeControl(game)}>
        {game.time_class ?? 'Unknown'}
      </span>
      <span className="accuracy" title="Your accuracy">
        {accuracy === null ? '–' : `${Math.round(accuracy)}%`}
      </span>
      <Counts game={game} />
      <span className="date">{shortDate(game.date_played)}</span>
      <span className="reviewed">
        {game.reviewed && (
          <span role="img" aria-label="Reviewed" title="Reviewed">
            <Check size={16} aria-hidden="true" />
          </span>
        )}
      </span>
    </a>
  )
}

interface Props {
  /** Changing this refreshes the rows already on screen. */
  progress: string
  filters: GameFilters
  onFilter: (filters: GameFilters) => void
  onImport: () => void
}

/** The first `count` games. A list this long can need more than one request. */
async function firstGames(filters: GameFilters, count: number): Promise<GamePage> {
  const starts = Array.from({ length: Math.ceil(count / MOST) }, (_, index) => index * MOST)
  const pages = await Promise.all(
    starts.map((start) => getGames(filters, start, Math.min(MOST, count - start))),
  )
  // A game can be in two pages if new ones came in between.
  const games = new Map(pages.flatMap((page) => page.games).map((game) => [game.id, game]))
  return { ...pages[0], games: [...games.values()] }
}

/** Give this a new `key` to reload it from the start. */
export function GameList({ progress, filters, onFilter, onImport }: Props) {
  // Remembers which filters it was loaded with, so lists never get mixed.
  const [page, setPage] = useState<(GamePage & { filters: GameFilters }) | null>(null)
  const [loadingMore, setLoadingMore] = useState(false)
  const [error, setError] = useState('')
  const latest = useRef({ page, filters })

  useEffect(() => {
    latest.current = { page, filters }
  }, [page, filters])

  useEffect(() => {
    let current = true
    const shown = latest.current.page
    const refreshing = shown?.filters === filters
    // Asks for all of them again: new games push the others down, and one I just reviewed
    // can drop out.
    firstGames(filters, refreshing ? Math.max(50, shown.games.length) : 50).then(
      (fresh) => {
        if (!current) return
        setPage({ ...fresh, filters })
        setError('')
      },
      (problem) => current && setError(messageOf(problem)),
    )
    return () => {
      current = false
    }
  }, [progress, filters])

  async function loadMore() {
    if (!page) return
    setLoadingMore(true)
    setError('')
    try {
      const next = await getGames(filters, page.games.length)
      if (latest.current.filters !== filters) return
      setPage((old) => old && { ...next, filters, games: [...old.games, ...next.games] })
    } catch (problem) {
      setError(messageOf(problem))
    } finally {
      setLoadingMore(false)
    }
  }

  if (!page) {
    if (error) return <p className="error" role="alert">{error}</p>
    return (
      <div className="loading" aria-busy="true" aria-label="Loading games">
        {Array.from({ length: 8 }, (_, index) => (
          <div key={index} className="game-row skeleton" />
        ))}
      </div>
    )
  }

  if (page.all_games === 0) {
    return (
      <div className="empty">
        <p>No games yet. Import some from Chess.com or Lichess.</p>
        <button type="button" className="go" onClick={onImport}>
          Import games
        </button>
      </div>
    )
  }

  const types = [null, ...TYPES.filter((name) => page.time_classes.includes(name))]
  return (
    <>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="filters">
        <SearchBox
          value={filters.search}
          onSearch={(search) => onFilter({ ...filters, search })}
        />
        <div className="switch" role="group" aria-label="Game type">
          {types.map((name) => (
            <button
              key={name ?? 'all'}
              type="button"
              aria-pressed={filters.timeClass === name}
              onClick={() => onFilter({ ...filters, timeClass: name })}
            >
              {name ?? 'All'}
            </button>
          ))}
        </div>
        <select
          aria-label="Result"
          value={filters.result ?? ''}
          onChange={(event) => {
            const result = RESULTS.find(({ value }) => value === event.target.value)?.value
            onFilter({ ...filters, result: result || null })
          }}
        >
          {RESULTS.map(({ value, name }) => (
            <option key={value} value={value}>{name}</option>
          ))}
        </select>
        <div className="switch">
          <button
            type="button"
            aria-pressed={filters.unreviewed}
            onClick={() => onFilter({ ...filters, unreviewed: !filters.unreviewed })}
          >
            Not reviewed
          </button>
        </div>
      </div>
      <p className="found" role="status">
        {isFiltered(page.filters) && page.total > 0 && `${page.total} of ${page.all_games} games`}
      </p>
      {page.games.length === 0 ? (
        <div className="empty">
          <p>No games match these filters.</p>
          <button type="button" onClick={() => onFilter(NO_FILTERS)}>
            Clear filters
          </button>
        </div>
      ) : (
        <div className="games">
          <div className="game-row headings" aria-hidden="true">
            <span />
            <span>Opponent</span>
            <span />
            <span>Result</span>
            <span>Opening</span>
            <span>Type</span>
            <span className="accuracy">Accuracy</span>
            <span>Your mistakes</span>
            <span className="date">Date</span>
            <span>Reviewed</span>
          </div>
          {page.games.map((game) => (
            <Row key={game.id} game={game} />
          ))}
        </div>
      )}
      {page.games.length < page.total && (
        <button type="button" className="more" onClick={loadMore} disabled={loadingMore}>
          Show more
        </button>
      )}
    </>
  )
}
