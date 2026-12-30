import type { Color } from '../../api'
import type { OthersMove } from './api'

/** With fewer games, results are mostly luck. */
const MIN_RESULTS = 20

export const played = ({ white, draw, black }: OthersMove) => white + draw + black

/** "45%", and "<1%" for what does happen but rarely. */
export function percent(part: number, whole: number): string {
  const share = whole ? (100 * part) / whole : 0
  return share > 0 && share < 1 ? '<1%' : `${Math.round(share)}%`
}

/** "3.2 million games", "1 game" */
export function gamesText(games: number): string {
  const number = new Intl.NumberFormat('en', {
    notation: 'compact', compactDisplay: 'long', maximumSignificantDigits: games < 1000 ? 3 : 2,
  }).format(games)
  return `${number} ${games === 1 ? 'game' : 'games'}`
}

/** How a move did for one color. Null if too few games had it. */
export function resultsFor(move: OthersMove, color: Color) {
  const games = played(move)
  if (games < MIN_RESULTS) return null
  return {
    won: percent(move[color], games),
    lost: percent(move[color === 'white' ? 'black' : 'white'], games),
    draw: percent(move.draw, games),
  }
}

/** The moves worth a row: what the user already has in the table stays out. */
export function newReplies(moves: OthersMove[], games: number, known: string[]): OthersMove[] {
  return moves.filter((move) => !known.includes(move.uci) && played(move) >= games / 100)
}
