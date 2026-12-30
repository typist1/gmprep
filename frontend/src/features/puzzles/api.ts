import { request } from '../../api'
import type { Color, EngineLine, Judgement, ReviewMove, TimeClass } from '../../api'
import type { PuzzleFilter } from './filter'

/** A position to solve. Holds nothing that gives the answer away. */
export interface Puzzle {
  id: number
  white: string | null
  black: string | null
  white_rating: number | null
  black_rating: number | null
  time_class: TimeClass | null
  date_played: string | null
  color: Color
  fen_before: string
  /** The opponent's move just before. */
  last_move: string | null
  time_left: number | null
  time_spent: number | null
}

export interface NextPuzzle {
  /** Null when nothing is due or new. */
  puzzle: Puzzle | null
  /** All of the user's puzzles, done or not. */
  total: number
  due: number
  fresh: number
  /** When the next one comes back, as YYYY-MM-DD. */
  next_due: string | null
}

export interface PuzzleAnswer {
  game_id: number
  /** The game up to the puzzle. */
  moves_before: string[]
  move: ReviewMove
}

/** A right move with more to find after it only gets the opponent's reply. */
export type PuzzleResult =
  | { reply: string }
  | {
      reply: null
      judgement: Judgement
      next_due: string
      /** Only sent once the puzzle is solved. */
      answer: PuzzleAnswer | null
    }

/** `today` is the user's own date, so puzzles come back in their morning. */
export async function getNextPuzzle(today: string, filter: PuzzleFilter): Promise<NextPuzzle> {
  const query = new URLSearchParams({ today, ...filter })
  return (await request(`/api/puzzles/next?${query}`)).json()
}

export async function getPuzzle(id: number): Promise<Puzzle> {
  return (await request(`/api/puzzles/${id}`)).json()
}

/** `line` is what was played from the puzzle so far, both sides. */
export async function tryPuzzle(
  id: number,
  line: string[],
  move: string,
  seconds: number,
  today: string,
): Promise<PuzzleResult> {
  return (await request(`/api/puzzles/${id}/try`, { line, move, seconds, today })).json()
}

/** The square of the piece to move. Counts as a miss. */
export async function hintPuzzle(
  id: number,
  line: string[],
  today: string,
): Promise<{ next_due: string; square: string }> {
  return (await request(`/api/puzzles/${id}/hint`, { line, today })).json()
}

/** `next_move` is the best move after `line`, or null at the puzzle's first move. */
export async function revealPuzzle(
  id: number,
  line: string[],
  today: string,
): Promise<{ next_due: string; answer: PuzzleAnswer; next_move: EngineLine | null }> {
  return (await request(`/api/puzzles/${id}/reveal`, { line, today })).json()
}
