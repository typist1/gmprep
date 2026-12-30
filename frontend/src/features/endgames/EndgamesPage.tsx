import { useCallback, useEffect, useState } from 'react'
import { ChevronRight } from 'lucide-react'
import { messageOf } from '../../lib/format'
import { IN_SESSION, inSession } from '../../lib/session'
import { checkOne, getEndgames } from './api'
import type { Endgame, Endgames } from './api'
import { Playing } from './Playing'
import { isKnown, noteOf, titleOf } from './words'
import '../training/train.css'
import './endgames.css'

/** Of my own ones. There are more every week. */
const FIRST = 8

const keyIn = (hash: string) => /^#\/endgames\/([\w-]+)/.exec(hash)?.[1] ?? ''

/** All endgames, or the one in the address. Today's session goes from one to the next. */
export function EndgamesPage() {
  const [hash, setHash] = useState(location.hash)
  const [found, setFound] = useState<Endgames | null>(null)
  const [error, setError] = useState('')
  /** Positions of my games left to look up, and why it stopped. */
  const [left, setLeft] = useState(0)
  const [stopped, setStopped] = useState('')
  const session = inSession(hash)
  const key = keyIn(hash)

  useEffect(() => {
    const follow = () => location.hash.startsWith('#/endgames') && setHash(location.hash)
    window.addEventListener('hashchange', follow)
    return () => window.removeEventListener('hashchange', follow)
  }, [])

  const load = useCallback(async () => {
    try {
      const latest = await getEndgames()
      setFound(latest)
      setError('')
      return latest
    } catch (problem) {
      setError(messageOf(problem))
      return null
    }
  }, [])

  // Loads the list, then looks up what's missing one by one, because Lichess wants that.
  useEffect(() => {
    let current = true
    async function start() {
      let count = (await load())?.to_check ?? 0
      if (!count) return
      try {
        while (current && count) {
          setLeft(count)
          count = (await checkOne()).to_check
        }
      } catch (problem) {
        if (current) setStopped(messageOf(problem))
      }
      if (!current) return
      setLeft(0)
      load()
    }
    start()
    return () => {
      current = false
    }
  }, [load])

  // The session has no list. It starts with the next one.
  const goTo = !session || key || !found ? '' : found.next && found.session.done < found.session.total
    ? `#/endgames/${found.next}${IN_SESSION}`
    : '#/train'
  useEffect(() => {
    if (goTo) location.replace(goTo)
  }, [goTo])

  if (!found || goTo) {
    return (
      <main className="page train">
        {error ? (
          <div className="empty">
            <p className="error" role="alert">{error}</p>
            <button type="button" className="go" onClick={load}>Try again</button>
          </div>
        ) : (
          <div className="session-shape skeleton loading" aria-busy="true" aria-label="Loading the endgames" />
        )}
      </main>
    )
  }

  const endgame = found.endgames.find((one) => one.key === key)
  if (endgame) {
    const more = found.next !== null && found.next !== key
    const next = session
      ? found.session.done < found.session.total && more
        ? { to: `#/endgames/${found.next}${IN_SESSION}`, name: 'Next endgame' }
        : { to: '#/train', name: 'Finish' }
      : more
        ? { to: `#/endgames/${found.next}`, name: 'Next endgame' }
        : { to: '#/endgames', name: 'All endgames' }
    return (
      <Playing
        key={key}
        endgame={endgame}
        session={session ? found.session : null}
        next={next}
        onSaved={load}
      />
    )
  }

  const mine = found.endgames.filter((one) => !isKnown(one))
  const known = found.endgames.filter(isKnown)
  const groups = [...new Set(known.map(({ group }) => group))]
  return (
    <main className="page train endgames">
      <div className="page-top">
        <h1>Endgames</h1>
        {found.next && <a className="go" href={`#/endgames/${found.next}`}>Play the next one</a>}
      </div>
      <p className="muted">
        With 7 pieces or fewer, Lichess's tablebase knows the result of every move. It checks each
        of yours and plays the other side. Only the positions are sent there.
      </p>
      <section>
        <h2>From your games</h2>
        {left > 0 ? (
          <p className="muted" role="status">Looking for more in your games. Positions left: {left}</p>
        ) : stopped ? (
          <p className="muted" role="status">Your games aren't all looked through yet. {stopped}</p>
        ) : (
          !mine.length && (
            <p className="muted">
              None yet. These are endgames from your analyzed games where you gave away a win or a
              draw.
            </p>
          )
        )}
        <Rows endgames={mine} />
      </section>
      {groups.map((group) => (
        <section key={group}>
          <h2>{group}</h2>
          <Rows endgames={known.filter((one) => one.group === group)} />
        </section>
      ))}
    </main>
  )
}

function Rows({ endgames }: { endgames: Endgame[] }) {
  const [all, setAll] = useState(false)
  const shown = all ? endgames : endgames.slice(0, FIRST)
  return (
    <>
      <ul>
        {shown.map((endgame) => (
          <li key={endgame.key}>
            <a className="train-row" href={`#/endgames/${endgame.key}`}>
              <span>
                <b>{titleOf(endgame)}</b>
                <small>{noteOf(endgame)}</small>
              </span>
              <ChevronRight size={18} aria-hidden="true" />
            </a>
          </li>
        ))}
      </ul>
      {shown.length < endgames.length && (
        <button type="button" onClick={() => setAll(true)}>Show all {endgames.length}</button>
      )}
    </>
  )
}
