import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import type { Site } from '../api'
import { messageOf, shortDate } from '../format'
import { fetchOpponent, getOpponents, removeOpponent } from './api'
import type { Opponent } from './api'
import { count } from './words'
import './opponents.css'

const SITES: { value: Site; label: string }[] = [
  { value: 'chess.com', label: 'Chess.com' },
  { value: 'lichess', label: 'Lichess' },
]
const siteName = (site: Site) => SITES.find(({ value }) => value === site)!.label

/** Adding a player, and the ones saved before. */
export function OpponentList() {
  const [opponents, setOpponents] = useState<Opponent[] | null>(null)
  const [site, setSite] = useState<Site>('chess.com')
  const [username, setUsername] = useState('')
  const [progress, setProgress] = useState('')
  const [error, setError] = useState('')
  const shown = useRef(true)

  useEffect(() => {
    shown.current = true
    getOpponents().then(setOpponents, (problem) => setError(messageOf(problem)))
    return () => {
      shown.current = false
    }
  }, [])

  async function get(from: Site, name: string) {
    setError('')
    setProgress('Getting their games')
    try {
      const id = await fetchOpponent(from, name, setProgress)
      // They are saved either way, but only open them if I'm still waiting here.
      if (shown.current) location.hash = `#/opponents/${id}/white`
    } catch (problem) {
      setError(messageOf(problem))
    } finally {
      setProgress('')
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    get(site, username.trim())
  }

  async function remove({ id }: Opponent) {
    setError('')
    try {
      await removeOpponent(id)
      setOpponents((all) => all && all.filter((one) => one.id !== id))
    } catch (problem) {
      setError(messageOf(problem))
    }
  }

  return (
    <main className="page opponents">
      <div className="page-top">
        <h1>Opponents</h1>
      </div>
      <form onSubmit={submit}>
        <fieldset disabled={!!progress}>
          <div className="switch" role="group" aria-label="Site">
            {SITES.map(({ value, label }) => (
              <button
                key={value}
                type="button"
                aria-pressed={site === value}
                onClick={() => setSite(value)}
              >
                {label}
              </button>
            ))}
          </div>
          <input
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            placeholder="Their username"
            aria-label="Their username"
            autoComplete="off"
            autoCapitalize="none"
            spellCheck={false}
            required
          />
          <button className="go" type="submit">Get their games</button>
        </fieldset>
      </form>
      {progress ? (
        <p role="status">{progress}</p>
      ) : (
        <p className="hint">
          Up to 300 public games of each type from the last year. They stay apart from your own games.
        </p>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      {opponents?.length === 0 && (
        <p className="empty">Nobody saved yet. Add who you play next.</p>
      )}
      {!!opponents?.length && (
        <ul>
          {opponents.map((opponent) => (
            <li key={opponent.id}>
              <a href={`#/opponents/${opponent.id}/white`}>
                <span>{opponent.name}</span>
                <small>
                  {siteName(opponent.site)}, {count(opponent.games, 'game')}, updated{' '}
                  {shortDate(opponent.fetched_at).replace('Today', 'today')}
                </small>
              </a>
              <button
                type="button"
                disabled={!!progress}
                aria-label={`Update ${opponent.name}`}
                onClick={() => get(opponent.site, opponent.username)}
              >
                Update
              </button>
              <button
                type="button"
                disabled={!!progress}
                aria-label={`Remove ${opponent.name}`}
                onClick={() => remove(opponent)}
              >
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}
    </main>
  )
}
