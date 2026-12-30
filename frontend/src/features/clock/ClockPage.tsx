import { useEffect, useState } from 'react'
import { HeaderNote } from '../../components/HeaderNote'
import { messageOf } from '../../lib/format'
import { inSession } from '../../lib/session'
import { getRound } from './api'
import type { Round } from './api'
import { Deciding } from './Deciding'
import { RoundOver } from './RoundOver'
import type { Decided } from './round'
import './clock.css'

/** Rounds of positions the user once thought long about. Today's session asks for one. */
export function ClockPage() {
  const [round, setRound] = useState<Round | null>(null)
  const [decided, setDecided] = useState<Decided[]>([])
  const [training] = useState(() => inSession(location.hash))
  const [error, setError] = useState('')

  const [asked, setAsked] = useState(0)

  useEffect(() => {
    let current = true
    getRound().then(
      (next) => {
        if (!current) return
        // The session's round goes on where it was left.
        const positions = training
          ? next.positions.slice(0, Math.max(0, next.size - next.done_today))
          : next.positions
        if (training && !positions.length) {
          location.replace('#/train')
          return
        }
        setRound({ ...next, positions })
        setDecided([])
        setError('')
      },
      (problem) => current && setError(messageOf(problem)),
    )
    return () => {
      current = false
    }
  }, [asked, training])

  const start = () => setAsked((count) => count + 1)

  if (error) {
    return (
      <main className="page">
        <div className="empty">
          <p className="error" role="alert">{error}</p>
          <button type="button" className="go" onClick={start}>
            Try again
          </button>
        </div>
      </main>
    )
  }
  if (!round) {
    return (
      <main className="review loading" aria-busy="true" aria-label="Loading positions">
        <section className="board-side">
          <div className="player" />
          <div className="eval-bar skeleton" />
          <div className="board skeleton" />
          <div className="player" />
        </section>
        <aside className="panel skeleton" />
      </main>
    )
  }

  const { positions } = round
  if (!positions.length) {
    return (
      <main className="page">
        <div className="empty">
          <h1>No positions for now</h1>
          <p className="muted">
            These come from analyzed games where you thought long about a move. Each one comes once.
          </p>
          <a href="#/train">Back to Train</a>
        </div>
      </main>
    )
  }
  if (decided.length === positions.length) {
    return (
      <RoundOver
        decided={decided}
        training={training}
        more={round.left > positions.length}
        onAgain={start}
      />
    )
  }
  const position = positions[decided.length]
  const earlier = training ? round.done_today : 0
  return (
    <>
      <HeaderNote>{training ? '' : `${decided.length + 1} of ${positions.length}`}</HeaderNote>
      <Deciding
        key={position.id}
        position={position}
        progress={training ? `${earlier + decided.length} of ${round.size} positions done` : ''}
        first={!decided.length}
        last={decided.length + 1 === positions.length}
        onNext={(latest) => setDecided([...decided, latest])}
      />
    </>
  )
}
