import type { ReviewMove, TimeClass } from '../../api'
import { clockAt } from '../../lib/evals'
import { severity, standing } from '../../lib/words'
import type { ReviewGame } from '../review/api'

/** Parts of the starting time, so 20 seconds and 3 seconds in 3+2. The first is the same as
 * LONG_THINK in the server's clock.py. */
const LONG_THINK = 9
const INSTANT = 60
const THINKS = 3

/** The same as the "low-time" puzzles in the server's puzzles.py. */
const LOW: Partial<Record<TimeClass, { seconds: number; words: string }>> = {
  bullet: { seconds: 20, words: '20 seconds' },
  blitz: { seconds: 60, words: 'a minute' },
  rapid: { seconds: 120, words: '2 minutes' },
  classical: { seconds: 300, words: '5 minutes' },
}

/** Where the user's time went in one game. */
export interface ClockStory {
  /** Their longest thinks, longest first. */
  thinks: ReviewMove[]
  /** The move that left them low on time. */
  low: {
    move: ReviewMove
    /** "a minute" */
    limit: string
    /** The opponent's clock at that point. */
    theirs: number | null
    /** The user's mistakes and blunders, and how many of them came later. */
    bad: number
    after: number
  } | null
  /** Their worst bad move played almost at once, with enough time left. */
  instant: { move: ReviewMove; left: number } | null
  /** For a game that ended on time. */
  ended: string
}

const isBad = (move: ReviewMove) => move.label === 'mistake' || move.label === 'blunder'
const inPlay = (move: ReviewMove) =>
  move.win_before !== null && move.win_before >= 10 && move.win_before <= 90

/** Null when there's nothing to tell. 'no clocks' when the game doesn't have them. */
export function clockStory(game: ReviewGame): ClockStory | 'no clocks' | null {
  const { moves, color, base_time: base, time_class: type } = game
  if (type === 'daily') return null
  if (moves.every((move) => move.clock_seconds === null)) return 'no clocks'
  const mine = moves.filter((move) => move.color === color)
  const limit = type ? LOW[type] : undefined
  const ended = endedOnTime(game)
  if (!base || !limit) return ended ? { thinks: [], low: null, instant: null, ended } : null

  const thinks = mine
    .filter((move) => (move.time_spent ?? 0) >= base / LONG_THINK)
    .sort((a, b) => b.time_spent! - a.time_spent!)
    .slice(0, THINKS)

  const reached =
    base > limit.seconds &&
    mine.find((move) => move.clock_seconds !== null && move.clock_seconds < limit.seconds)
  const bad = mine.filter(isBad)
  const low = reached
    ? {
        move: reached,
        limit: limit.words,
        theirs: clockAt(moves, reached.ply, color === 'white' ? 'black' : 'white', base),
        bad: bad.length,
        after: bad.filter((move) => move.ply > reached.ply).length,
      }
    : null

  const [instant] = bad
    .filter((move) => inPlay(move) && move.time_spent !== null && move.time_spent < base / INSTANT)
    .map((move) => ({ move, left: clockAt(moves, move.ply - 1, color, base) ?? 0 }))
    .filter(({ left }) => left >= limit.seconds)
    .sort((a, b) => (b.move.win_lost ?? 0) - (a.move.win_lost ?? 0))

  if (!thinks.length && !low && !instant && !ended) return null
  return { thinks, low, instant: instant ?? null, ended }
}

function endedOnTime({ moves, color, result, ended }: ReviewGame): string {
  if (ended !== 'timeout' || result === 'draw') return ''
  const last = moves[moves.length - 1]
  const how = result === color ? 'You won on time' : 'You lost on time'
  if (last.win_after === null) return `${how}.`
  const win = last.color === color ? last.win_after : 100 - last.win_after
  return `${how} while you were ${standing(win)}.`
}

/** How a long think turned out. Never says it was needless, since that can't be known. */
export function turnedOut(move: ReviewMove): string {
  if (move.label === null || move.win_before === null) return ''
  if (move.label !== 'good') return severity(move.label, move.win_lost ?? 0)
  if (move.win_before > 90) return 'already winning'
  if (move.win_before < 10) return 'already losing'
  if (move.uci === move.best_move) return 'the best move'
  return (move.win_lost ?? 0) < 2 ? 'a good move' : 'a decent move'
}

/** "4 of your 5 bad moves came after that." Empty when it says nothing. */
export function badAfter({ bad, after }: { bad: number; after: number }): string {
  if (!after) return ''
  if (bad === 1) return 'Your only bad move came after that.'
  if (after === bad) return `${bad === 2 ? 'Both' : `All ${bad}`} of your bad moves came after that.`
  return `${after} of your ${bad} bad moves came after that.`
}
