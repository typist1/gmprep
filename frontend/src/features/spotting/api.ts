import { request } from '../../api'
import type { Color, Judgement, Tactic, TimeClass } from '../../api'

/** A move the user played, without a word about whether it was safe. */
export interface Position {
  id: number
  white: string | null
  black: string | null
  white_rating: number | null
  black_rating: number | null
  time_class: TimeClass
  date_played: string | null
  color: Color
  san: string
  uci: string
  fen_before: string
  last_move: string
}

export interface Result {
  unsafe: boolean
  /** Whether the user's reply punishes the move. */
  found: boolean
  /** Of that reply. Null if the user said the move is safe. */
  judgement: Judgement | null
  /** Null for a safe move, and when only the user saw that it isn't one. */
  tactic: Tactic | null
  /** How the move is punished, starting with the opponent's reply. Empty without a tactic. */
  line: string[]
  /** The eval after the move, from White's side. */
  cp: number | null
  mate: number | null
  win: number
  game_id: number
  ply: number
}

/** All tries so far. */
export interface SoFar {
  unsafe: number
  found: number
  /** Unsafe moves where the user said so, but their reply wasn't the reason. */
  felt: number
  safe: number
  trusted: number
}

/** Empty when there aren't enough new moves for a round. */
export async function getRound(): Promise<Position[]> {
  return (await (await request('/api/spot')).json()).positions
}

/** `reply` is null for "it's safe". Only the first answer to a move is saved. */
export async function answer(id: number, reply: string | null): Promise<Result> {
  return (await request(`/api/spot/${id}`, { reply })).json()
}

export async function getSoFar(): Promise<SoFar> {
  return (await request('/api/spot/so-far')).json()
}
