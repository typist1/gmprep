import { useEffect, useRef, useState } from 'react'
import { getGames } from '../api'
import type { Game } from '../api'
import { formatDate, messageOf } from '../format'

const STATUS: Record<Game['status'], string> = {
  pending: 'Not analyzed',
  first: 'Partly analyzed',
  second: 'Analyzed',
  failed: 'Failed',
}

function outcome(game: Game): 'Win' | 'Loss' | 'Draw' {
  if (game.result === 'draw') return 'Draw'
  return game.result === game.color ? 'Win' : 'Loss'
}

function accuracy(game: Game): string {
  const value = game.color === 'white' ? game.white_accuracy : game.black_accuracy
  return value === null ? '–' : `${Math.round(value)}%`
}

function timeControl(game: Game): string {
  if (game.base_time === null) return ''
  const minutes = game.base_time / 60
  const base = game.base_time < 60 ? `${game.base_time}s` : `${+minutes.toFixed(1)}`
  return ` ${base}+${game.increment ?? 0}`
}

function Player({ name, rating, mine }: { name: string | null; rating: number | null; mine: boolean }) {
  return (
    <span className={mine ? 'mine' : undefined}>
      {name ?? 'Unknown'}
      {rating !== null && <span className="hint"> ({rating})</span>}
    </span>
  )
}

/** Give this a new `key` to reload it from the start. Changing `progress` refreshes
 * the rows already on screen. */
export function GameList({ progress }: { progress: number }) {
  const [games, setGames] = useState<Game[]>([])
  const [total, setTotal] = useState<number | null>(null)
  const [puzzles, setPuzzles] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const shown = useRef(0)

  useEffect(() => {
    let current = true
    // The server sends at most 200 rows at a time.
    const size = Math.min(200, Math.max(50, shown.current))
    getGames(0, size)
      .then(
        (page) => {
          if (!current) return
          setGames((old) => [...page.games, ...old.slice(size)])
          setError('')
          setTotal(page.total)
          setPuzzles(page.puzzles)
        },
        (problem) => current && setError(messageOf(problem)),
      )
      .finally(() => current && setLoading(false))
    return () => {
      current = false
    }
  }, [progress])

  useEffect(() => {
    shown.current = games.length
  }, [games])

  async function loadMore() {
    setLoading(true)
    setError('')
    try {
      const page = await getGames(games.length)
      setGames([...games, ...page.games])
      setTotal(page.total)
      setPuzzles(page.puzzles)
    } catch (problem) {
      setError(messageOf(problem))
    } finally {
      setLoading(false)
    }
  }

  return (
    <section>
      <h2>Your games{total !== null && ` (${total})`}</h2>
      {puzzles > 0 && (
        <p className="list-note">
          {puzzles} {puzzles === 1 ? 'puzzle' : 'puzzles'} from your mistakes so far.
        </p>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      {total === 0 && <p>No games yet. Import some above.</p>}
      {games.length > 0 && (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Date</th>
                <th>White</th>
                <th>Black</th>
                <th>You</th>
                <th>Result</th>
                <th>Type</th>
                <th>Opening</th>
                <th>Accuracy</th>
                <th>Puzzles</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {games.map((game) => (
                <tr key={game.id}>
                  <td className="nowrap">
                    {game.url ? (
                      <a href={game.url} target="_blank" rel="noreferrer">
                        {formatDate(game.date_played)}
                      </a>
                    ) : (
                      formatDate(game.date_played)
                    )}
                  </td>
                  <td>
                    <Player name={game.white} rating={game.white_rating} mine={game.color === 'white'} />
                  </td>
                  <td>
                    <Player name={game.black} rating={game.black_rating} mine={game.color === 'black'} />
                  </td>
                  <td>{game.color}</td>
                  <td>
                    <span className={outcome(game).toLowerCase()}>{outcome(game)}</span>
                    {game.ended && game.ended !== 'draw' && <span className="hint"> {game.ended}</span>}
                  </td>
                  <td className="nowrap">
                    {game.time_class ?? 'Unknown'}
                    {timeControl(game)}
                  </td>
                  <td>{game.opening_name ?? game.opening_code ?? 'Unknown'}</td>
                  <td>{accuracy(game)}</td>
                  <td>{game.status === 'second' ? game.puzzles : '–'}</td>
                  <td className="nowrap">{STATUS[game.status]}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {loading && <p className="hint">Loading games…</p>}
      {!loading && total !== null && games.length < total && (
        <button type="button" onClick={loadMore}>
          Show more
        </button>
      )}
    </section>
  )
}
