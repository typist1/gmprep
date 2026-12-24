import { useEffect, useState } from 'react'
import { getSoFar } from './api'
import type { SoFar } from './api'
import { count, isRight, shortVerdict } from './words'
import type { Answered } from './words'

/** Dangers missed and false alarms, apart. */
export function RoundOver({ answered, onAgain }: { answered: Answered[]; onAgain: () => void }) {
  const round = count(answered)
  const right = answered.filter(isRight).length
  const [soFar, setSoFar] = useState<SoFar | null>(null)

  useEffect(() => {
    let current = true
    // The round is complete without it, so a failure shows nothing.
    getSoFar().then((found) => current && setSoFar(found), () => {})
    return () => {
      current = false
    }
  }, [])

  const more = soFar && soFar.unsafe + soFar.safe > answered.length ? soFar : null
  const row = (name: string, part: (of: SoFar) => string) => (
    <tr>
      <th scope="row">{name}</th>
      <td>{part(round)}</td>
      {more && <td>{part(more)}</td>}
    </tr>
  )
  return (
    <main className="page spot-round">
      <h1>
        {right} right out of {answered.length}
      </h1>
      <table>
        <thead>
          <tr>
            <td />
            <th scope="col">This round</th>
            {more && <th scope="col">All rounds</th>}
          </tr>
        </thead>
        <tbody>
          {row('Dangers you found', ({ found, unsafe }) => `${found} of ${unsafe}`)}
          {row('Seen as unsafe, wrong reply', ({ felt }) => `${felt}`)}
          {row('Safe moves you trusted', ({ trusted, safe }) => `${trusted} of ${safe}`)}
        </tbody>
      </table>
      <p className="muted">
        In a real game far fewer of your moves are unsafe than here, and nothing tells you which.
      </p>
      <ol>
        {answered.map((one) => (
          <li key={one.position.id}>
            <a
              href={`#/games/${one.result.game_id}/${one.result.ply}`}
              target="_blank"
              rel="noreferrer"
              title="See the full game"
            >
              {one.position.san}
            </a>
            <span className={isRight(one) ? 'muted' : undefined}>{shortVerdict(one)}</span>
          </li>
        ))}
      </ol>
      <div className="actions">
        <button type="button" className="go" onClick={onAgain}>
          Another round
        </button>
        <a href="#/train">Back to Train</a>
      </div>
    </main>
  )
}
