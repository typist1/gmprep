import { useCallback, useEffect, useState } from 'react'
import { SessionBar } from '../../components/SessionBar'
import { named } from '../../lib/choices'
import { daysAway, messageOf } from '../../lib/format'
import { inSession } from '../../lib/session'
import { addressOf } from '../../lib/walk'
import { getDrills } from './api'
import type { Drills } from './api'
import { Drilling } from './Drilling'
import type { Result } from './Drilling'
import { filterIn, filterOf } from './rounds'
import './drills.css'

/** Asks the moves of the repertoire. Opened from today's session, it asks only the
 * session's moves and then goes back there. */
export function DrillsPage() {
  const [hash, setHash] = useState(location.hash)

  useEffect(() => {
    const follow = () => location.hash.startsWith('#/drills') && setHash(location.hash)
    window.addEventListener('hashchange', follow)
    return () => window.removeEventListener('hashchange', follow)
  }, [])

  // Another filter starts over.
  return <Practice key={hash} filter={filterIn(hash)} session={inSession(hash)} />
}

interface Loaded {
  found: Drills
  /** How the moves before it went, to show at the end. */
  results: Result[] | null
  /** Counts the loads, so the same moves start over too. */
  number: number
}

function Practice({ filter, session }: { filter: string; session: boolean }) {
  const [loaded, setLoaded] = useState<Loaded | null>(null)
  const [started, setStarted] = useState(true)
  const [error, setError] = useState('')

  const load = useCallback(
    async (results: Result[] | null, more = false) => {
      setError('')
      try {
        const found = await getDrills(session ? '?session=true' : filter, more)
        if (!location.hash.startsWith('#/drills')) return // left while it was loading
        if (session && !found.runs.length) {
          location.replace('#/train') // the back button would only lead here again
          return
        }
        setLoaded((old) => ({ found, results, number: (old?.number ?? 0) + 1 }))
        setStarted(!results || session)
      } catch (problem) {
        setError(messageOf(problem))
      }
    },
    [filter, session],
  )

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- it only clears an old error
    load(null)
  }, [load])

  const ended = useCallback((results: Result[]) => load(results), [load])

  if (error) {
    return (
      <main className="page">
        <div className="empty">
          <p className="error" role="alert">{error}</p>
          <button type="button" className="go" onClick={() => load(loaded?.results ?? null)}>Try again</button>
        </div>
      </main>
    )
  }
  if (!loaded) {
    return (
      <main className="review loading" aria-busy="true" aria-label="Loading your drills">
        <section className="board-side">
          <div className="player" />
          <div className="eval-bar empty" />
          <div className="board skeleton" />
          <div className="player" />
        </section>
        <aside className="panel skeleton" />
      </main>
    )
  }

  const { found, results, number } = loaded
  if (found.all === 0) {
    return (
      <main className="page">
        <div className="empty">
          <h1>No moves to drill yet</h1>
          <p className="muted">
            Drills ask for the moves you saved in your repertoire. It can start from what you already play.
          </p>
          <a className="button go" href="#/repertoire">Go to your repertoire</a>
        </div>
      </main>
    )
  }

  if (started && found.runs.length) {
    return (
      <Drilling
        key={number}
        runs={found.runs}
        onEnd={ended}
        top={(done) =>
          session ? (
            <SessionBar>
              {found.session.done + done} of {found.session.total} moves done
            </SessionBar>
          ) : (
            <Filter found={found} filter={filter} />
          )
        }
      />
    )
  }

  const waiting = found.runs.length > 0
  const more = found.total > 0 && !waiting
  return (
    <main className="page">
      <div className="empty drills">
        <Filter found={found} filter={filter} />
        <h1>{results ? 'Done with these' : found.total ? "You're caught up" : 'No moves here'}</h1>
        {results && <Summary results={results} />}
        {!found.total && <p className="muted">None of your saved moves are on this line.</p>}
        {more && (
          <p className="muted">
            {found.next_due && `The next move comes back ${daysAway(found.next_due)}. `}
            {found.fresh > 0 &&
              `${found.fresh} new ${found.fresh === 1 ? 'move is' : 'moves are'} left for the next days, a few at a time.`}
          </p>
        )}
        {waiting && (
          <button type="button" className="go" onClick={() => setStarted(true)} autoFocus>
            {filter.includes('at=') ? 'Drill this again' : 'Keep going'}
          </button>
        )}
        {more && (
          <button type="button" onClick={() => load(null, true)}>Drill more anyway</button>
        )}
        <a href="#/train">Back to Train</a>
      </div>
    </main>
  )
}

/** Which moves to drill. An opening means its moves and everything after them. */
function Filter({ found, filter }: { found: Drills; filter: string }) {
  const colors = (['white', 'black'] as const).map((color) => ({
    color,
    name: color === 'white' ? 'White' : 'Black',
    openings: found.openings.filter((opening) => opening.color === color),
  }))
  const known = ['', ...colors.map(({ color }) => filterOf(color)),
    ...found.openings.map(({ color, line }) => filterOf(color, line))]
  return (
    <select
      aria-label="Which moves"
      value={filter}
      onChange={(event) => (location.hash = `#/drills${event.target.value}`)}
    >
      <option value="">All your moves</option>
      {!known.includes(filter) && <option value={filter}>The line you chose</option>}
      {colors.map(({ color, name, openings }) => (
        <optgroup key={color} label={`As ${name}`}>
          <option value={filterOf(color)}>Everything as {name}</option>
          {openings.map((opening) => (
            <option key={opening.name} value={filterOf(color, opening.line)}>{opening.name}</option>
          ))}
        </optgroup>
      ))}
    </select>
  )
}

/** How it went, with the missed moves to look at. */
function Summary({ results }: { results: Result[] }) {
  const missed = results.filter(({ right }) => !right)
  return (
    <>
      <p className="muted">
        {missed.length
          ? `${results.length - missed.length} of ${results.length} right the first time. You missed:`
          : results.length === 1 ? 'You got it right.' : `All ${results.length} right the first time.`}
      </p>
      {missed.length > 0 && (
        <ul>
          {missed.map(({ ask, run }) => (
            <li key={ask.position}>
              <a
                href={addressOf(
                  { color: run.color, moves: run.moves.slice(0, ask.ply + 1), type: null, days: null },
                  'repertoire',
                )}
              >
                {named({ ply: ask.ply + 1, san: ask.san })}
              </a>{' '}
              <small>{run.name ?? 'Unnamed opening'}</small>
            </li>
          ))}
        </ul>
      )}
    </>
  )
}
