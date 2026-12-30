import { useCallback, useEffect, useRef, useState } from 'react'
import { HeaderNote } from '../../components/HeaderNote'
import { daysAway, messageOf } from '../../lib/format'
import { IN_SESSION, inSession } from '../../lib/session'
import { getExercise, getNextExercise } from './api'
import type { Exercise, NextExercise } from './api'
import { Playing } from './Playing'
import './playout.css'

function idFromAddress(): number | null {
  const match = /^#\/playout\/(\d+)/.exec(location.hash)
  return match ? Number(match[1]) : null
}

/** Winning positions I didn't win, one after another. Today's session asks for one. */
export function PlayoutPage() {
  const [exercise, setExercise] = useState<Exercise | null>(null)
  const [left, setLeft] = useState<NextExercise | null>(null)
  const [training] = useState(() => inSession(location.hash))
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const skipped = useRef<number[]>([])

  const open = useCallback(
    async (wanted: number | null, stillHere: () => boolean = () => true) => {
      try {
        const [next, asked] = await Promise.all([
          getNextExercise(skipped.current),
          // A position in the address wins. If it's gone, start with another one.
          wanted === null ? null : getExercise(wanted).catch(() => null),
        ])
        if (!stillHere() || !location.hash.startsWith('#/playout')) return
        const found = asked ?? next.exercise
        const id = found ? `/${found.game_id}` : ''
        history.replaceState(null, '', `#/playout${id}${training ? IN_SESSION : ''}`)
        setLeft(next)
        setExercise(found)
      } catch (problem) {
        if (stillHere()) setError(messageOf(problem))
      }
      setLoading(false)
    },
    [training],
  )

  useEffect(() => {
    let current = true
    open(idFromAddress(), () => current)
    return () => {
      current = false
    }
  }, [open])

  function next() {
    setError('')
    open(null)
  }

  function skip() {
    skipped.current.push(exercise!.game_id)
    next()
  }

  if (exercise) {
    return (
      <>
        <HeaderNote>{left && !training ? `${left.due} to retry, ${left.fresh} new` : ''}</HeaderNote>
        <Playing
          key={exercise.game_id}
          exercise={exercise}
          pageError={error}
          training={training}
          onSkip={skip}
          onNext={next}
        />
      </>
    )
  }
  if (loading) {
    return (
      <main className="review loading" aria-busy="true" aria-label="Loading the position">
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
  return (
    <main className="page">
      <div className="empty">
        {error ? (
          <>
            <p className="error" role="alert">{error}</p>
            <button type="button" className="go" onClick={next}>
              Try again
            </button>
          </>
        ) : left?.total ? (
          <>
            <h1>No more positions for now</h1>
            {left.next_due && (
              <p className="muted">The next one comes back {daysAway(left.next_due)}.</p>
            )}
            <a href="#/train">Back to Train</a>
          </>
        ) : (
          <>
            <h1>Nothing to play out yet</h1>
            <p className="muted">
              These come from analyzed games where you were clearly winning but didn't win.
            </p>
            <a href="#/train">Back to Train</a>
          </>
        )}
      </div>
    </main>
  )
}
