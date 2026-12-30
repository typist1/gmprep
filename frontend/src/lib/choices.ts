import type { Color } from '../api'
import { describeLine } from './tree'
import type { LineMove } from './tree'
import { START, moveNumber, positionOf } from './walk'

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
