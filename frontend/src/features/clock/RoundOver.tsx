import { useEffect, useState } from 'react'
import { spentText } from '../../lib/evals'
import { getSoFar } from './api'
import type { SoFar } from './api'
import { summary, verdictNow, verdictThen } from './round'
import type { Decided } from './round'

interface Props {
  decided: Decided[]
  training: boolean
  /** Whether there are positions for another round. */
  more: boolean
  onAgain: () => void
}

/** The quick choices next to the long thinks. */
export function RoundOver({ decided, training, more, onAgain }: Props) {
  const { good, goodInGame, ranOut, seconds, secondsInGame } = summary(decided)
  const type = decided[0].position.time_class
  const [soFar, setSoFar] = useState<SoFar | null>(null)

  useEffect(() => {
    let current = true
    // The round is complete without it, so a failure shows nothing.
    getSoFar(type).then((found) => current && setSoFar(found), () => {})
    return () => {
      current = false
    }
  }, [type])

  return (
    <main className="page clock-round">
      <h1>
        {good} good {good === 1 ? 'move' : 'moves'} out of {decided.length}
      </h1>
      <p>
        In the games it was {goodInGame}. You took {seconds} {seconds === 1 ? 'second' : 'seconds'} on
        average now, and {secondsInGame} then.
        {ranOut > 0 && ` The time ran out ${ranOut === 1 ? 'once' : `${ranOut} times`}.`}
      </p>
      {soFar && soFar.tried > decided.length && (
        <p>
          All {soFar.tried} {type} positions so far: {soFar.good} good now, {soFar.good_in_game} in the
          games.
        </p>
      )}
      <p className="muted">You've had these positions before, which makes them a little easier now.</p>
      <div className="round-row" aria-hidden="true">
        <small>Now</small>
        <small>In the game</small>
      </div>
      <ol>
        {decided.map(({ position, result, san, seconds: taken }) => (
          <li key={position.id} className="round-row">
            <span>
              <b>{san || 'No move'}</b>
              <small>
                {result.judgement && `${spentText(taken)}, `}
                {verdictNow(position, result)}
              </small>
            </span>
            <span>
              <a
                href={`#/games/${result.answer.game_id}/${result.answer.ply}`}
                target="_blank"
                rel="noreferrer"
                title="See the full game"
              >
                {result.answer.san}
              </a>
              <small>
                {spentText(position.time_spent)}, {verdictThen(result)}
              </small>
            </span>
          </li>
        ))}
      </ol>
      <div className="actions">
        {training ? (
          <a className="go" href="#/train">Back to today's session</a>
        ) : (
          <>
            {more && (
              <button type="button" className="go" onClick={onAgain}>
                Another round
              </button>
            )}
            <a href="#/train">Back to Train</a>
          </>
        )}
      </div>
    </main>
  )
}
