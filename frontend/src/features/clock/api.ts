import { request } from '../../api'
import type { Color, EngineLine, Judgement, Label, TimeClass } from '../../api'
import { day } from '../training/api'

/** Where the user once thought long. Holds nothing about how it turned out. */
export interface Position {
  id: number
  white: string | null
  black: string | null
  white_rating: number | null
  black_rating: number | null
  time_class: TimeClass
  date_played: string | null
  color: Color
  /** Before the opponent's last move, and after it. */
  fen_earlier: string
  last_move: string
  fen_before: string
  time_left: number | null
  /** In the game. */
  time_spent: number
  /** How long the user gets now. */
  seconds: number
}

export interface Round {
  positions: Position[]
  /** How many a whole round has. */
  size: number
  done_today: number
  /** Everything not tried yet, this round included. */
  left: number
}

export interface Answer {
  game_id: number
  ply: number
  /** What the user played in the game, and how that went. */
  san: string
  uci: string
  label: Label
  win_lost: number
  cp_after: number | null
  mate_after: number | null
  best: EngineLine
}

export interface Result {
  /** Null when the time ran out. */
  judgement: Judgement | null
  answer: Answer
}

export interface SoFar {
  tried: number
  good: number
  good_in_game: number
}

export async function getRound(): Promise<Round> {
  return (await request(`/api/clock?${day()}`)).json()
}

/** `move` is null when the time ran out. Only the first choice in a position is saved. */
export async function choose(id: number, move: string | null, seconds: number): Promise<Result> {
  return (await request(`/api/clock/${id}`, { move, seconds })).json()
}

export async function getSoFar(timeClass: TimeClass): Promise<SoFar> {
  return (await request(`/api/clock/so-far/${timeClass}`)).json()
}
