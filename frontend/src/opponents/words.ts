import type { Color } from '../api'
import type { SavedMoves } from '../repertoire/api'
import { named } from '../repertoire/choices'
import { describeLine } from '../review/tree'
import { LATER, explain } from '../review/words'
import { START, moveNumber, positionOf } from '../openings/walk'
import type { Exploit, Prep, Tally, TheirMistake, ToPrepare } from './api'

export const count = (number: number, one: string) => `${number} ${one}${number === 1 ? '' : 's'}`

export function tally({ games, won, lost, draw }: Tally): string {
  return `${count(games, 'game')}: ${won} won, ${lost} lost${draw ? `, ${draw} drawn` : ''}`
}

/** How often something should come up. Never sharper than a few dozen games can say. */
export function odds(chance: number): string {
  if (chance >= 0.85) return 'Almost every game'
  if (chance >= 0.7) return 'About 3 in 4 games'
  if (chance >= 0.6) return 'About 2 in 3 games'
  if (chance >= 0.42) return 'About half the games'
  return `About 1 in ${Math.round(1 / chance)} games`
}

/** Why a position is on the list, and how much that is based on. */
export const reason = (row: ToPrepare): string =>
  `${mySide(row)}. Seen in ${count(row.games, 'game')} of theirs.`

function mySide({ met, bad }: ToPrepare): string {
  if (!met) return 'New to you'
  if (bad >= 2) return `You went wrong ${bad === met ? `all ${met}` : `${bad} of ${met}`} times`
  return met === 1 ? 'You met it once' : `You met it ${met} times`
}

/** "1. e4 c5 2. Nf3" */
export function inWords(line: string[]): string {
  return describeLine(START, line)
    .map(({ san }, index) => (index % 2 ? san : `${moveNumber(index + 1)}${san}`))
    .join(' ')
}

/** "1. e4", never split over two lines of a sentence. */
const unbroken = (ply: number, san: string) => named({ ply, san }).replace(' ', '\u00a0')

/** What they start with, as a sentence. Null if there's nothing to go on. */
export function opener(data: Prep, color: Color, saved: SavedMoves): string | null {
  let at = START
  let before = 'They open with'
  if (color === 'white') {
    const move = saved[positionOf(START)] ?? data.usual[positionOf(START)]
    if (!move) return null
    const [first] = describeLine(START, [move])
    at = first.fen
    before = `Against your ${unbroken(1, first.san)} they play`
  }
  const position = data.positions[positionOf(at)]
  const ply = color === 'white' ? 2 : 1
  const [most, second] = (position?.moves ?? [])
    .filter(({ games }) => games > 1)
    .toSorted((a, b) => b.games - a.games)
  if (!position || !most) return null
  const then = second ? `, and ${unbroken(ply, second.san)} in ${second.games}` : ''
  return `${before} ${unbroken(ply, most.san)} in ${most.games} of ${count(position.games, 'game')}${then}.`
}

/** How often they went wrong here. */
export const often = ({ times, games }: TheirMistake): string =>
  times === games
    ? `${times === 2 ? 'Both' : `All ${times}`} times they were here`
    : `${times} of the ${games} times they were here`

/** What it takes to get there. */
export function plan({ chance, other_plan, fits }: Exploit): string {
  const comes = odds(chance)
  if (fits) return `${comes}. Fits the moves you play.`
  if (!other_plan) return `${comes} if you play for it.`
  return `${comes} if you play ${unbroken(other_plan.ply, other_plan.san)}, which isn't your usual move.`
}

/** What their move let me do, or what they didn't see. Empty if there's nothing to name. */
export function tacticText({ allowed, missed }: TheirMistake, side?: 'allowed' | 'missed'): string {
  const which = side ?? (allowed ? 'allowed' : 'missed')
  const tactic = which === 'allowed' ? allowed : missed
  if (!tactic) return ''
  const [name, how] = explain(tactic)
  const start = which === 'allowed' ? 'It allows' : 'They missed'
  return `${start} ${name}${LATER[tactic.later]}: ${tactic.san} ${how}.`
}
