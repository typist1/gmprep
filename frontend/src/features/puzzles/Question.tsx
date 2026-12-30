import { Check } from 'lucide-react'
import type { Puzzle } from '../../api'
import { shortDate } from '../../lib/format'
import { clockText } from '../../lib/evals'
import { describeLine, pieceOn } from '../../lib/tree'

function spent(seconds: number): string {
  if (seconds < 1) return 'less than a second'
  const whole = Math.round(seconds)
  if (whole < 60) return whole === 1 ? '1 second' : `${whole} seconds`
  return `${Math.floor(whole / 60)}m ${whole % 60}s`
}

interface Props {
  puzzle: Puzzle
  /** What was found so far with the replies. Empty at the first move. */
  path: string[]
  hint: string // a square
}

export function Question({ puzzle, path, hint }: Props) {
  const played = describeLine(puzzle.fen_before, path)
  const [mine, reply] = played.slice(-2)
  const clue = hint && (
    <p className="text-best" role="status">
      Hint: move your {pieceOn(reply?.fen ?? puzzle.fen_before, hint)}.
    </p>
  )
  if (reply) {
    return (
      <div className="verdict" role="status">
        <h1 className="solved">
          <Check size={20} aria-hidden="true" />
          {mine.san} is right
        </h1>
        <p className="muted">
          {puzzle.color === 'white' ? 'Black' : 'White'} replies {reply.san}. Now find the next move.
        </p>
        {clue}
      </div>
    )
  }
  const date = shortDate(puzzle.date_played)
  return (
    <div className="verdict">
      <h1>{puzzle.color === 'white' ? 'White' : 'Black'} to move</h1>
      <p className="muted">Find something better than what you played.</p>
      {clue}
      <dl className="facts">
        <dt>Game</dt>
        <dd>
          {puzzle.time_class ?? 'Unknown type'}, {date === 'Today' ? 'today' : date}
        </dd>
        <dt>Time you had left</dt>
        <dd>{clockText(puzzle.time_left)}</dd>
        <dt>Time you spent</dt>
        <dd>{puzzle.time_spent === null ? 'No clock data' : spent(puzzle.time_spent)}</dd>
      </dl>
    </div>
  )
}
