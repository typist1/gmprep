import type { ReviewMove } from '../../api'
import { clockText, spentText } from '../../lib/evals'
import { moveNumber } from '../../lib/walk'
import { severity } from '../../lib/words'
import type { ReviewGame } from '../review/api'
import { badAfter, clockStory, turnedOut } from './story'
import './clock.css'

/** Where the time went, at the start of a review. */
export function ClockNotes({ game, onOpen }: { game: ReviewGame; onOpen: (ply: number) => void }) {
  const story = clockStory(game)
  if (!story) return null
  if (story === 'no clocks') return <p className="muted">No clock data for this game.</p>
  const { thinks, low, instant, ended } = story
  const link = (move: ReviewMove) => (
    <button type="button" className="line-move" onClick={() => onOpen(move.ply)}>
      {moveNumber(move.ply)}
      {move.san}
    </button>
  )
  return (
    <section className="clock-notes">
      <h2>Your clock</h2>
      {ended && <p>{ended}</p>}
      {low && (
        <p>
          You went under {low.limit} with {link(low.move)}
          {low.theirs !== null && `, when your opponent had ${clockText(low.theirs)}`}. {badAfter(low)}
        </p>
      )}
      {instant && (
        <p>
          You played {link(instant.move)} almost at once with {clockText(instant.left)} left. It was{' '}
          {severity(instant.move.label as 'mistake' | 'blunder', instant.move.win_lost ?? 0)}.
        </p>
      )}
      {thinks.length > 0 && (
        <>
          <h2>{thinks.length === 1 ? 'Your longest think' : 'Your longest thinks'}</h2>
          <ul>
            {thinks.map((move) => (
              <li key={move.ply}>
                {link(move)}
                <span>{spentText(move.time_spent)}</span>
                <span className="muted">{turnedOut(move)}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}
