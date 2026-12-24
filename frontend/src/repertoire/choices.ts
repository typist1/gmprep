import type { Color } from '../api'
import { START, moveNumber, positionOf } from '../openings/walk'
import { describeLine } from '../review/tree'
import type { LineMove } from '../review/tree'
import type { PgnChange, SavedMoves } from './api'

/** One of the user's moves on a line. */
export interface MyPly {
  ply: number
  san: string
  move: string
  position: string
}

/** The user's own moves on a line from the start. */
export function myPlies(steps: LineMove[], color: Color): MyPly[] {
  return steps.flatMap(({ san, uci }, index) =>
    (index % 2 === 0) === (color === 'white')
      ? [{ ply: index + 1, san, move: uci, position: positionOf(steps[index - 1]?.fen ?? START) }]
      : [],
  )
}

/** "3. Bb5" or "3... a6" */
export const named = ({ ply, san }: { ply: number; san: string }) => `${moveNumber(ply)}${san}`

export function sanOf(position: string, move: string): string {
  return describeLine(`${position} 0 1`, [move])[0]?.san ?? move
}

/** What saving a line would do to the saved moves. */
export function changesTo(plies: MyPly[], saved: SavedMoves) {
  const changes = plies.filter(({ position, move }) => saved[position] !== move)
  return {
    changes,
    /** The ones that replace another move. */
    replaced: changes.flatMap((ply) => {
      const old = saved[ply.position]
      return old ? [{ ...ply, old: sanOf(ply.position, old) }] : []
    }),
  }
}

/** The end of a line in words: "3. f3 e6", or "2... Nc6 3. Bb5". */
export function lastMoves(line: string[], count = 2): string {
  const steps = describeLine(START, line)
  const from = Math.max(0, steps.length - count)
  return steps
    .slice(from)
    .map(({ san }, index) =>
      index === 0 || (from + index) % 2 === 0 ? named({ ply: from + index + 1, san }) : san,
    )
    .join(' ')
}

const many = (count: number, one: string) => `${count} ${one}${count === 1 ? '' : 's'}`

/** What an import did, and what it left alone. */
export function importNote({ before, different, left_out, others, unreadable }: PgnChange): string {
  const parts = [before.length ? `Added ${many(before.length, 'move')}.` : 'Nothing new to add.']
  if (different) parts.push(`You kept your own move in ${many(different, 'position')}.`)
  if (left_out) {
    parts.push(`${many(left_out, 'move')} after a different choice ${left_out === 1 ? 'was' : 'were'} left out.`)
  }
  if (others) parts.push(`${many(others, 'other option')} for your moves ${others === 1 ? 'was' : 'were'} skipped.`)
  if (unreadable) parts.push(`${many(unreadable, 'game')} couldn't be read to the end.`)
  return parts.join(' ')
}
