import { positionOf } from '../../lib/walk'
import type { Openings, Position } from './api'

/** Where a line leaves the user's games: the last position that several of them
 * reached, and the move that was played from there on this line. */
export function leftAt(data: Openings, fens: string[], moves: string[]) {
  for (let at = moves.length - 1; at >= 0; at--) {
    const from: Position | undefined = data.positions[positionOf(fens[at])]
    if (from) return { at, move: from.moves.find(({ uci }) => uci === moves[at]) ?? null }
  }
  return { at: 0, move: null }
}
