import type { Color } from '../../api'
import type { Ask, Run } from './api'

/** How many moves play by themselves before the first question. The rest is already there. */
const LEAD = 8

export interface RoundAsk extends Ask {
  /** Shows the move instead of asking for it. */
  show: boolean
  /** Whether the answer is saved. Asking again in the same session isn't. */
  counts: boolean
}

/** One time through a line. */
export interface Round extends Run {
  asks: RoundAsk[]
}

/** The line up to the last of these moves. */
function upTo(run: Run, asks: RoundAsk[]): Round {
  return { ...run, moves: run.moves.slice(0, asks[asks.length - 1].ply + 1), asks }
}

/** A line with new moves is played twice: they're shown first and asked right after. */
export function roundsOf(runs: Run[]): Round[] {
  return runs.flatMap((run) => {
    const first = run.asks.map((ask) => ({ ...ask, show: ask.fresh, counts: !ask.fresh }))
    const fresh = run.asks
      .filter((ask) => ask.fresh)
      .map((ask) => ({ ...ask, show: false, counts: true }))
    return fresh.length ? [upTo(run, first), upTo(run, fresh)] : [upTo(run, first)]
  })
}

/** The missed moves of a round once more, for the end of the session. */
export function againFor(round: Round, missed: string[]): Round | null {
  const asks = round.asks
    .filter(({ position }) => missed.includes(position))
    .map((ask) => ({ ...ask, show: false, counts: false }))
  return asks.length ? upTo(round, asks) : null
}

/** How many moves are on the board when a round starts. It goes back only as far as it
 * differs from the line before, and always leaves the opponent's last move to see. */
export function startOf(round: Round, before: string[]): number {
  const { moves, asks: [{ ply }] } = round
  let shared = 0
  while (shared < before.length && before[shared] === moves[shared]) shared++
  return Math.max(0, ply - LEAD, Math.min(shared, ply - 1))
}

/** The part of an address that says which moves to drill, like ?color=white&at=e2e4-c7c5 */
export function filterOf(color: Color | null, line: string[] = []): string {
  if (!color) return ''
  return `?color=${color}${line.length ? `&at=${line.join('-')}` : ''}`
}

/** The filter of an address, without anything the page doesn't know. */
export function filterIn(hash: string): string {
  const query = new URLSearchParams(hash.split('?')[1])
  const color = query.get('color')
  if (color !== 'white' && color !== 'black') return ''
  return filterOf(color, query.get('at')?.split('-'))
}
