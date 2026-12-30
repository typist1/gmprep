import { useEffect, useState } from 'react'
import { HeaderNote } from '../../components/HeaderNote'
import { messageOf } from '../../lib/format'
import { getRound } from './api'
import type { Position } from './api'
import { Checking } from './Checking'
import { RoundOver } from './RoundOver'
import type { Answered } from './words'
import './spotting.css'

/** Rounds of moves the user once played, some of which could be punished. */
export function SpotPage() {
  const [positions, setPositions] = useState<Position[] | null>(null)
  const [answered, setAnswered] = useState<Answered[]>([])
  const [error, setError] = useState('')
  const [asked, setAsked] = useState(0)

  useEffect(() => {
    let current = true
    getRound().then(
      (next) => {
        if (!current) return
        setPositions(next)
        setAnswered([])
        setError('')
      },
      (problem) => current && setError(messageOf(problem)),
    )
    return () => {
      current = false
    }
  }, [asked])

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
  if (!positions) {
    return (
      <main className="review loading" aria-busy="true" aria-label="Loading moves">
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
  if (!positions.length) {
    return (
      <main className="page">
        <div className="empty">
          <h1>Not enough moves for a round</h1>
          <p className="muted">
            A round needs a few moves that allowed a tactic. They come from your analyzed games, and
            each one comes once.
          </p>
          <a href="#/train">Back to Train</a>
        </div>
      </main>
    )
  }
  if (answered.length === positions.length) return <RoundOver answered={answered} onAgain={start} />
  const position = positions[answered.length]
  return (
    <>
      <HeaderNote>{`${answered.length + 1} of ${positions.length}`}</HeaderNote>
      <Checking
        key={position.id}
        position={position}
        last={answered.length + 1 === positions.length}
        onNext={(latest) => setAnswered([...answered, latest])}
      />
    </>
  )
}
