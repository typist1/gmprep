import { useCallback, useEffect, useRef, useState } from 'react'
import { getNextPuzzle, getPuzzle } from '../../api'
import type { NextPuzzle, Puzzle } from '../../api'
import { HeaderNote } from '../../components/HeaderNote'
import { daysAway, messageOf, toDateInput } from '../../lib/format'
import { getSessionPuzzle } from '../train/api'
import type { SessionPuzzle } from '../train/api'
import { IN_SESSION, inSession } from '../../lib/session'
import { filterFrom, filterName, filterQuery, isFiltered } from './filter'
import type { PuzzleFilter } from './filter'
import { Solving } from './Solving'

const today = () => toDateInput(new Date())

function idFromAddress(): number | null {
  const match = /^#\/puzzles\/(\d+)/.exec(location.hash)
  return match ? Number(match[1]) : null
}

/** Shows one puzzle after another, for as long as there are any. Opened from today's
 * session, it only shows the session's puzzles and then goes back there. */
export function PuzzlePage() {
  const [puzzle, setPuzzle] = useState<Puzzle | null>(null)
  const [filter, setFilter] = useState<PuzzleFilter>(() => filterFrom(location.hash))
  const [answered, setAnswered] = useState(false)
  const [training] = useState(() => inSession(location.hash))
  const [left, setLeft] = useState<NextPuzzle | SessionPuzzle | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  /** Loaded while the user reads the answer, so the next puzzle opens at once. */
  const upcoming = useRef<Promise<NextPuzzle> | null>(null)

  /** Changes with the filter, so answers about the previous one can be dropped. */
  const session = useRef(0)

  const ask = useCallback(
    (only: PuzzleFilter) => (training ? getSessionPuzzle() : getNextPuzzle(today(), only)),
    [training],
  )

  const show = useCallback((next: Puzzle | null, only: PuzzleFilter) => {
    if (!location.hash.startsWith('#/puzzles')) return // left while it was loading
    if (training && !next) {
      location.replace('#/train') // the back button would only lead here again
      return
    }
    setPuzzle(next)
    setAnswered(false)
    setLoading(false)
    history.replaceState(null, '', `#/puzzles${next ? `/${next.id}` : ''}${training ? IN_SESSION : filterQuery(only)}`)
  }, [training])

  useEffect(() => {
    let current = true
    const id = idFromAddress()
    const only = filterFrom(location.hash)
    const counts = ask(only)
    // A puzzle in the address wins. If it's gone, start with another one.
    const wanted = id === null ? null : getPuzzle(id).catch(() => null)
    Promise.all([counts, wanted]).then(
      ([next, asked]) => {
        if (!current) return
        setLeft(next)
        show(asked ?? next.puzzle, only)
      },
      (problem) => {
        if (!current) return
        setError(messageOf(problem))
        setLoading(false)
      },
    )
    return () => {
      current = false
    }
  }, [show, ask])

  const prepareNext = useCallback(() => {
    setAnswered(true)
    const asked = session.current
    const loading = ask(filter)
    upcoming.current = loading
    loading.then(
      (next) => {
        if (session.current === asked) setLeft(next)
      },
      () => {
        if (session.current === asked) upcoming.current = null // asked again when wanted
      },
    )
  }, [ask, filter])

  const goNext = useCallback(async () => {
    setError('')
    const asked = session.current
    try {
      const next = await (upcoming.current ?? ask(filter))
      if (session.current !== asked) return
      upcoming.current = null
      setLeft(next)
      show(next.puzzle, filter)
    } catch (problem) {
      setError(messageOf(problem))
    }
  }, [show, ask, filter])

  /** Back to all puzzles. The one on the board stays. */
  async function clearFilter() {
    const asked = ++session.current
    upcoming.current = null
    setFilter({})
    setError('')
    history.replaceState(null, '', puzzle ? `#/puzzles/${puzzle.id}` : '#/puzzles')
    try {
      const next = await getNextPuzzle(today(), {})
      if (session.current !== asked) return
      setLeft(next)
      if (!puzzle) show(next.puzzle, {})
    } catch (problem) {
      if (session.current === asked) setError(messageOf(problem))
    }
  }

  const filtered = isFiltered(filter)
  const steps = left && 'session' in left ? left.session : null
  const count = left && left.total > 0 && !training ? `${left.due} to review, ${left.fresh} new` : ''

  if (puzzle) {
    return (
      <>
        <HeaderNote>{count}</HeaderNote>
        <Solving
          key={puzzle.id}
          puzzle={puzzle}
          pageError={error}
          practicing={filtered ? filterName(filter, answered) : ''}
          onShowAll={clearFilter}
          session={steps}
          onAnswered={prepareNext}
          onNext={goNext}
        />
      </>
    )
  }
  if (loading) {
    return (
      <main className="review loading" aria-busy="true" aria-label="Loading puzzle">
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
      {error ? (
        <div className="empty">
          <p className="error" role="alert">{error}</p>
          <button type="button" className="go" onClick={goNext}>
            Try again
          </button>
        </div>
      ) : filtered ? (
        <div className="empty">
          <h1>{left?.total ? "You're caught up on these" : 'No puzzles match this'}</h1>
          {left?.next_due && (
            <p className="muted">The next one comes back {daysAway(left.next_due)}.</p>
          )}
          <button type="button" className="go" onClick={clearFilter}>
            Practice all puzzles
          </button>
        </div>
      ) : left?.total ? (
        <div className="empty">
          <h1>You're all caught up</h1>
          <p className="muted">
            {left.next_due && `The next puzzle comes back ${daysAway(left.next_due)}. `}
            New ones come from the games you import.
          </p>
          <a href="#/">Go to your games</a>
        </div>
      ) : (
        <div className="empty">
          <h1>No puzzles yet</h1>
          <p className="muted">They're made from your own mistakes, once your games are analyzed.</p>
          <a href="#/">Go to your games</a>
        </div>
      )}
    </main>
  )
}
