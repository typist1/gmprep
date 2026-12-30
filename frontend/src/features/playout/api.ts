import { request } from '../../api'
import type { Color, Label, TimeClass } from '../../api'
import type { Eval } from '../../lib/evals'
import { toDateInput } from '../../lib/format'

/** A winning position from a game the user didn't win. */
export interface Exercise {
  game_id: number
  white: string | null
  black: string | null
  white_rating: number | null
  black_rating: number | null
  time_class: TimeClass | null
  date_played: string | null
  outcome: 'lost' | 'draw'
  /** checkmate, resigned, timeout and so on. */
  ended: string | null
  /** Whether it was still winning after the user's last move of the game. */
  still_winning: boolean | null
  color: Color
  /** The move of the game it starts at. */
  ply: number
  fen_before: string
  last_move: string
  time_left: number | null
  moves_before: string[]
  /** Like the best move, only shown once it's over. */
  start: Eval
  best_move: string | null
}

export interface NextExercise {
  /** Null when nothing is due or new. */
  exercise: Exercise | null
  total: number
  due: number
  fresh: number
  /** When the next one comes back, as YYYY-MM-DD. */
  next_due: string | null
}

export type Ended =
  | 'checkmate' | 'stockfish resigned' | 'held'
  | 'checkmated' | 'stalemate' | 'repetition' | 'fifty moves' | 'material' | 'slipped' | 'resigned'

export interface Over {
  ended: Ended
  converted: boolean
  /** Null for a retry that isn't saved. */
  next_due: string | null
}

export interface Answer {
  /** The position after the user's move. */
  eval: Eval
  label: Label
  /** Null when the user's move ended it. */
  reply: string | null
  /** What Stockfish would play for the user next. */
  best: string | null
  over: Over | null
}

/** What was played from the exercise's position. */
export interface Played {
  exercise: Exercise
  moves: string[]
  /** A retry from the middle, which isn't saved. */
  practice: boolean
}

const today = () => toDateInput(new Date())

const body = ({ exercise, moves, practice }: Played) => ({
  ply: exercise.ply,
  moves: [...exercise.moves_before, ...moves],
  today: today(),
  practice,
})

/** `skip` has the games the user doesn't want now. */
export async function getNextExercise(skip: number[]): Promise<NextExercise> {
  const query = new URLSearchParams({ today: today() })
  for (const id of skip) query.append('skip', String(id))
  return (await request(`/api/playout?${query}`)).json()
}

export async function getExercise(gameId: number): Promise<Exercise> {
  return (await request(`/api/playout/${gameId}`)).json()
}

/** Sends the user's last move. `wins` has one for the start and each of their moves before. */
export async function sendMove(played: Played, wins: number[]): Promise<Answer> {
  const path = `/api/playout/${played.exercise.game_id}/move`
  return (await request(path, { ...body(played), wins })).json()
}

export async function resign(played: Played): Promise<Over> {
  return (await request(`/api/playout/${played.exercise.game_id}/resign`, body(played))).json()
}
