import { useEffect, useRef, useState } from 'react'
import { Check } from 'lucide-react'
import { getGames } from '../api'
import type { Game, GameFilters, GamePage, TimeClass } from '../api'
import { messageOf, outcome, shortDate } from '../format'

const TYPE_ORDER: TimeClass[] = ['bullet', 'blitz', 'rapid', 'classical', 'daily']
const RESULTS = [
  { value: null, name: 'Any result' },
  { value: 'won', name: 'Won' },
  { value: 'lost', name: 'Lost' },
  { value: 'draw', name: 'Draw' },
] as const
const NO_FILTERS: GameFilters = { timeClass: null, result: null }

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
    // The server sends at most 200 rows at a time.
    const size = refreshing ? Math.min(200, Math.max(50, shown.games.length)) : 50
    getGames(filters, 0, size).then(
      (fresh) => {
        if (!current) return
        // New games push the others down, so go by id instead of by place.
        const ids = new Set(fresh.games.map((game) => game.id))
        setPage((old) => ({
          ...fresh,
          filters,
          games:
            old?.filters === filters
              ? [...fresh.games, ...old.games.filter((game) => !ids.has(game.id))]
              : fresh.games,
        }))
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

  const types = [null, ...TYPE_ORDER.filter((name) => page.time_classes.includes(name))]
  return (
    <>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="filters">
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
        <div className="switch" role="group" aria-label="Result">
          {RESULTS.map(({ value, name }) => (
            <button
              key={name}
              type="button"
              aria-pressed={filters.result === value}
              onClick={() => onFilter({ ...filters, result: value })}
            >
              {name}
            </button>
          ))}
        </div>
      </div>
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
