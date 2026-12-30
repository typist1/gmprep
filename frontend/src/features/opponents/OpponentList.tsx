import { useEffect, useState } from 'react'
import type { Site } from '../../api'
import { messageOf, shortDate } from '../../lib/format'
import type { Opponent } from './api'
import { FindPlayer } from './FindPlayer'
import { Progress } from './Progress'
import { getGames, remove, useWaiting } from './useWaiting'
import { busyWith, keyOf, statusOf } from './waiting'
import { count } from './words'
import './opponents.css'

const SITE_NAMES = { 'chess.com': 'Chess.com', lichess: 'Lichess' }

/** Finding a player, the ones on their way, and the ones saved before. */
export function OpponentList() {
  const { everyone, error: problem, stuck } = useWaiting()
  const [error, setError] = useState('')
  /** The one I just asked for. Opens by itself if I'm still here when the games are in. */
  const [next, setNext] = useState('')

  const opponents = everyone?.opponents ?? []
  const running = (everyone ? busyWith(everyone) : []).map((key) => statusOf(key, everyone!))
  const coming = running.filter((one) => one.step === 'fetching').map(({ key }) => key)
  const status = next && everyone ? statusOf(next, everyone) : null
  const openId = status?.step === 'checking' || status?.step === 'ready' ? status.opponent.id : 0

  useEffect(() => {
    if (openId) location.hash = `#/opponents/${openId}/white`
  }, [openId])

  async function attempt(action: () => Promise<void>) {
    setError('')
    try {
      await action()
    } catch (reason) {
      setError(messageOf(reason))
    }
  }

  const get = (player: { site: Site; username: string }) =>
    attempt(async () => {
      await getGames(player.site, player.username)
      setNext(keyOf(player))
    })

  return (
    <main className="page opponents">
      <div className="page-top">
        <h1>Opponents</h1>
      </div>
      <p>See what someone plays, where they go wrong in the opening, and how to get there.</p>
      {running.map((one) =>
        one.step === 'fetching' || one.step === 'checking' ? (
          <Progress key={one.key} waiting={one} stuck={stuck} />
        ) : null,
      )}
      <FindPlayer saved={opponents} busy={coming} onPick={get} />
      {(error || problem) && <p className="error" role="alert">{error || problem}</p>}
      {opponents.length > 0 && (
        <section>
          <h2>Saved</h2>
          <ul>
            {opponents.map((opponent) => (
              <Saved
                key={opponent.id}
                opponent={opponent}
                busy={coming.includes(keyOf(opponent))}
                onUpdate={() => get(opponent)}
                onRemove={() => attempt(() => remove(opponent))}
              />
            ))}
          </ul>
        </section>
      )}
    </main>
  )
}

interface SavedProps {
  opponent: Opponent
  busy: boolean
  onUpdate: () => void
  onRemove: () => void
}

function Saved({ opponent, busy, onUpdate, onRemove }: SavedProps) {
  const { id, name, site, games, fetched_at } = opponent
  return (
    <li>
      <a href={`#/opponents/${id}/white`}>
        <span>{name}</span>
        <small>
          {SITE_NAMES[site]}, {count(games, 'game')}, updated {shortDate(fetched_at).replace('Today', 'today')}
        </small>
      </a>
      <button type="button" disabled={busy} aria-label={`Update ${name}`} onClick={onUpdate}>
        Update
      </button>
      <button type="button" disabled={busy} aria-label={`Remove ${name}`} onClick={onRemove}>
        Remove
      </button>
    </li>
  )
}
