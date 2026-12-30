import type { Color, Label } from '../../api'
import type { Eval } from '../../lib/evals'
import { consequence } from '../../lib/words'
import type { Ended, Exercise } from './api'

/** The first one is the starting position, then there is one after each of the user's moves. */
export interface Turn {
  eval: Eval
  /** How good the move was. */
  label: Label | null
  /** What Stockfish would play for the user next. */
  best: string | null
}

/** The turn whose eval belongs to the position after `at` moves. The user moves first. */
export const turnAt = (at: number): number => Math.ceil(at / 2)

/** The user's side of an eval. */
export const winFor = (color: Color, { win }: Eval): number => (color === 'white' ? win : 100 - win)

/** Win % points that make one move worth pointing out, the same as for a mistake. */
const WORTH_NAMING = 10

/** The turn whose move gave away the most, or null if no single one did. */
export function worstTurn(turns: Turn[], color: Color): number | null {
  let worst = null
  let most = WORTH_NAMING
  for (let turn = 1; turn < turns.length; turn++) {
    const lost = winFor(color, turns[turn - 1].eval) - winFor(color, turns[turn].eval)
    if (lost >= most) {
      worst = turn
      most = lost
    }
  }
  return worst
}

/** "You went from winning to about even." */
export function whatItDid(turns: Turn[], turn: number, color: Color): string {
  const [before, after] = [turns[turn - 1].eval, turns[turn].eval]
  return consequence(
    {
      color,
      mate_before: before.mate,
      mate_after: after.mate,
      win_before: winFor(color, before),
      win_after: winFor(color, after),
    },
    true,
  )
}

/** How the real game went from here. */
export function story({ outcome, ended, still_winning }: Exercise): string {
  if (outcome === 'draw') return 'You were clearly winning here, but the game ended in a draw.'
  if (ended !== 'timeout') return 'You were clearly winning here, but lost the game.'
  if (still_winning) return 'You were still winning when your time ran out. The position was fine.'
  return 'You were clearly winning here, then it slipped and your time ran out.'
}

export const RESULTS: Record<Ended, { title: string; note: string }> = {
  checkmate: { title: 'Checkmate, you won it', note: '' },
  'stockfish resigned': { title: 'Stockfish resigns', note: 'The position is as good as won.' },
  held: { title: 'You kept the win', note: 'You were still clearly winning after 40 moves.' },
  checkmated: { title: 'You got checkmated', note: '' },
  stalemate: { title: "It's a draw", note: "Stalemate: there's no legal move." },
  repetition: { title: "It's a draw", note: 'The same position came up three times.' },
  'fifty moves': {
    title: "It's a draw",
    note: 'There were 50 moves without a capture or a pawn move.',
  },
  material: { title: "It's a draw", note: "There aren't enough pieces left to checkmate." },
  slipped: { title: 'The win is gone', note: "So there's no need to play it to the end." },
  resigned: { title: 'You resigned', note: '' },
}
