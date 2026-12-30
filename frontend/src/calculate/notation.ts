import { Chess } from 'chess.js'

export const MOST_CANDIDATES = 8
export const MOST_PLIES = 12

export interface Typed {
  /** The moves up to the first one that can't be read, in uci. */
  moves: string[]
  /** Empty if everything could be read. */
  error: string
}

/** The moves in a text like "24. Nc5 Ne5 25.Kg3", without numbers and marks. */
function words(text: string): string[] {
  return text
    .replace(/\d+\s*[.…]+/g, ' ')
    .replace(/…/g, ' ')
    .split(/[\s,;]+/)
    .map((word) => word.replace(/^\.+/, '').replace(/[!?]+$/, '').replace(/0-0-0/, 'O-O-O').replace(/0-0/, 'O-O'))
    .filter(Boolean)
}

function play(chess: Chess, word: string) {
  try {
    return chess.move(word)
  } catch {
    return null
  }
}

/** Moves that follow each other. */
export function readLine(fen: string, text: string): Typed {
  const chess = new Chess(fen)
  const moves: string[] = []
  let before = ''
  for (const word of words(text)) {
    if (moves.length === MOST_PLIES) return { moves, error: `Up to ${MOST_PLIES} moves, both sides together.` }
    const move = play(chess, word)
    if (!move) return { moves, error: `${word} can't be played${before && ` after ${before}`}.` }
    moves.push(move.lan)
    before = move.san
  }
  return { moves, error: '' }
}

/** Different moves for the same position. */
export function readCandidates(fen: string, text: string): Typed {
  const moves: string[] = []
  for (const word of words(text)) {
    const move = play(new Chess(fen), word)
    if (!move) return { moves, error: `${word} can't be played here.` }
    if (!moves.includes(move.lan)) moves.push(move.lan)
  }
  if (moves.length > MOST_CANDIDATES) {
    return { moves: moves.slice(0, MOST_CANDIDATES), error: `Up to ${MOST_CANDIDATES} moves.` }
  }
  return { moves, error: '' }
}
