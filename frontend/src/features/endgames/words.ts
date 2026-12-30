import type { Color } from '../../api'
import { daysAway, shortDate } from '../../lib/format'
import { RESULTS } from '../playout/turns'
import type { Answer, Ended, Endgame, KnownEndgame } from './api'

const NAMES = { white: 'White', black: 'Black' }

export const isKnown = (endgame: Endgame): endgame is KnownEndgame => 'group' in endgame

/** "Lucena position", or "Against somebody, Dec 22". */
export function titleOf(endgame: Endgame): string {
  if (isKnown(endgame)) return endgame.name
  const opponent = (endgame.color === 'white' ? endgame.black : endgame.white) ?? 'an unknown player'
  const date = shortDate(endgame.date_played).replace('Today', 'today')
  return `Against ${opponent}, ${endgame.date_played ? date : 'no date'}`
}

/** "Win with White", and after a try "Win with White. You kept it last time, and it comes back in 7 days." */
export function noteOf({ goal, color, kept, next_due }: Endgame): string {
  const task = goal === 'win' ? `Win with ${NAMES[color]}` : `Hold the draw with ${NAMES[color]}`
  if (!next_due) return task
  const last = kept ? 'You kept it' : 'You gave it away'
  return `${task}. ${last} last time, and it comes back ${daysAway(next_due)}`
}

/** "Kf6 keeps the win" */
export const keeps = (san: string, goal: 'win' | 'draw'): string => `${san} keeps the ${goal}`

/** The other moves that are as good, after the best one. */
export function alsoRight(sans: string[]): string {
  if (sans.length === 0) return 'Nothing else does.'
  if (sans.length > 3) return `So do ${sans.length} other moves.`
  const last = sans[sans.length - 1]
  if (sans.length === 1) return `So does ${last}.`
  return `So do ${sans.slice(0, -1).join(', ')} and ${last}.`
}

/** What a move that gave the result away did. `reply` is what punishes it. */
export function whatWentWrong(
  { ended, result }: Pick<Answer, 'ended' | 'result'>,
  goal: 'win' | 'draw',
  color: Color,
  san: string,
  reply: string,
): { title: string; note: string } {
  if (ended !== 'slipped') return RESULTS[ended as Exclude<Ended, 'finished' | 'held' | 'slipped'>]
  const other = NAMES[color === 'white' ? 'black' : 'white']
  const answer = reply && ` after ${reply}`
  if (result === 'loss') return { title: `${san} loses`, note: `${other} wins${answer}.` }
  return { title: `${san} gives away the ${goal}`, note: `It's a draw${answer}.` }
}

/** Why it's over, once the result was kept. */
export function whyOver(ended: Ended, goal: 'win' | 'draw'): string {
  if (ended === 'checkmate') return "It's checkmate."
  if (ended === 'finished') return 'Only the king is left, so the rest is easy.'
  if (ended === 'held') {
    const moves = goal === 'win' ? 40 : 15
    return `It's still a ${goal} after ${moves} moves. That's enough.`
  }
  return RESULTS[ended].note
}
