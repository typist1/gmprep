import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { User } from 'lucide-react'
import { messageOf, shortDate } from '../../lib/format'
import { findPlayers } from './api'
import type { Found, Opponent, Player } from './api'
import { keyOf } from './waiting'

const TYPING_MS = 400
const SITE_NAMES = { 'chess.com': 'Chess.com', lichess: 'Lichess' }

interface Props {
  saved: Opponent[]
  /** Keys of the ones on their way. */
  busy: string[]
  onPick: (player: Player) => void
}

/** Type a name and see who that is on both sites, before getting anyone's games. */
export function FindPlayer({ saved, busy, onPick }: Props) {
  const [text, setText] = useState('')
  const [result, setResult] = useState<{ name: string; found: Found[]; error: string } | null>(null)
  const name = text.trim().toLowerCase()
  const asking = name.length >= 2
  const current = asking && result?.name === name ? result : null

  useEffect(() => {
    if (!asking) return
    let latest = true
    const timer = window.setTimeout(async () => {
      let found: Found[] = []
      let error = ''
      try {
        found = await findPlayers(name)
      } catch (problem) {
        error = messageOf(problem)
      }
      if (latest) setResult({ name, found, error })
    }, TYPING_MS)
    return () => {
      latest = false
      window.clearTimeout(timer)
    }
  }, [name, asking])

  function submit(event: FormEvent) {
    event.preventDefault()
    const exact = (current?.found ?? []).flatMap(({ players }) => players).filter((one) => one.username === name)
    // With the same name on both sites, only the user knows which one it is.
    if (exact.length === 1) onPick(exact[0])
  }

  return (
    <form className="find-player" onSubmit={submit}>
      <input
        value={text}
        onChange={(event) => setText(event.target.value)}
        placeholder="Their Chess.com or Lichess username"
        aria-label="Their Chess.com or Lichess username"
        autoComplete="off"
        autoCapitalize="none"
        spellCheck={false}
        maxLength={30}
      />
      {!asking && <p className="hint">Pick the right player, and their recent public games come in. They stay apart from your own.</p>}
      {asking && !current && <p className="hint" role="status">Looking on both sites</p>}
      {current?.error && <p className="error" role="alert">{current.error}</p>}
      {current?.found.map(({ site, players, error }) => (
        <section key={site} aria-label={SITE_NAMES[site]}>
          <h2>{SITE_NAMES[site]}</h2>
          {error && <p className="error">{error}</p>}
          {!error && !players.length && <p className="muted">Nobody has this name here.</p>}
          {players.length > 0 && players[0].username !== name && (
            <p className="muted">Nobody has exactly this name here. These are similar:</p>
          )}
          {players.map((player) => {
            const key = keyOf(player)
            const known = saved.find((one) => keyOf(one) === key)
            return known && !busy.includes(key) ? (
              <a key={key} className="player-card" href={`#/opponents/${known.id}/white`}>
                <Who player={player} />
                <b>Open</b>
              </a>
            ) : (
              <button
                key={key}
                type="button"
                className="player-card"
                disabled={busy.includes(key)}
                onClick={() => onPick(player)}
              >
                <Who player={player} />
                <b>{busy.includes(key) ? 'On its way' : 'Get games'}</b>
              </button>
            )
          })}
        </section>
      ))}
    </form>
  )
}

function Who({ player }: { player: Player }) {
  const { site, name, title, real_name, ratings, last_seen, closed } = player
  const [broken, setBroken] = useState(false)
  const types = Object.entries(ratings).map(([type, rating]) => `${type} ${rating}`)
  return (
    <>
      <span className={site === 'lichess' ? 'picture small' : 'picture'}>
        {player.picture && !broken ? (
          <img src={player.picture} alt="" referrerPolicy="no-referrer" onError={() => setBroken(true)} />
        ) : (
          <User size={24} aria-hidden="true" />
        )}
      </span>
      <span className="who">
        <span>
          {title && <b>{title} </b>}
          {name}
          {real_name && <small> {real_name}</small>}
        </span>
        <small>
          {types.length ? types.join(', ') : 'No rated games'}
          {closed ? '. Closed account' : last_seen && `. Last seen ${shortDate(last_seen).replace('Today', 'today')}`}
        </small>
      </span>
    </>
  )
}
