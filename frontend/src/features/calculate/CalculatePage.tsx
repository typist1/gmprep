import { useEffect, useState } from 'react'
import { HeaderNote } from '../../components/HeaderNote'
import { messageOf } from '../../lib/format'
import { getNext, getPosition } from './api'
import type { Next, Position } from './api'
import { Calculating } from './Calculating'
import './calculate.css'

/** The position in the address, so a reload shows the same one. */
function idFromAddress(): number | null {
  const id = Number(location.hash.split('?')[0].split('/')[2])
  return Number.isInteger(id) && id > 0 ? id : null
}

export function CalculatePage() {
  const [position, setPosition] = useState<Position | null>(null)
  const [counts, setCounts] = useState<Next | null>(null)
  const [error, setError] = useState('')
  const [asked, setAsked] = useState(0)

  useEffect(() => {
    let current = true
    async function load() {
      const id = asked ? null : idFromAddress()
      // An old address can lead to a position that's gone. Then any other one will do.
      const [next, kept] = await Promise.all([getNext(), id ? getPosition(id).catch(() => null) : null])
      if (!current) return
      const shown = kept ?? next.position
      setCounts(next)
      setPosition(shown)
      setError('')
      history.replaceState(null, '', shown ? `#/calculate/${shown.id}` : '#/calculate')
    }
    load().catch((problem) => current && setError(messageOf(problem)))
    return () => {
      current = false
    }
  }, [asked])

  const next = () => {
    setPosition(null)
    setCounts(null)
    setAsked((count) => count + 1)
  }

  if (error) {
    return (
      <main className="page">
        <div className="empty">
          <p className="error" role="alert">{error}</p>
          <button type="button" className="go" onClick={next}>
            Try again
          </button>
        </div>
      </main>
    )
  }
  if (!counts) {
    return (
      <main className="review loading" aria-busy="true" aria-label="Loading a position">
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
  if (!position) {
    const { unsearched, tried } = counts
    return (
      <main className="page">
        <div className="empty">
          <h1>{tried ? 'No new positions right now' : 'No hard positions yet'}</h1>
          <p className="muted">
            {unsearched
              ? `The worker looks for them in your games when it has nothing else to do. ${unsearched} ${unsearched === 1 ? 'game is' : 'games are'} left to search, so keep it running.`
              : 'Every game was searched. New ones come from the games you import.'}
          </p>
          <a href="#/train">Back to Train</a>
        </div>
      </main>
    )
  }
  return (
    <>
      <HeaderNote>
        {counts.tried
          ? `Right move in ${counts.found} of ${counts.tried}, whole line in ${counts.held}`
          : `${counts.left} to work out`}
      </HeaderNote>
      <Calculating key={position.id} position={position} onNext={next} />
    </>
  )
}
