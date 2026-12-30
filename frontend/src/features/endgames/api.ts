import { request } from '../../api'
import type { Color, TimeClass } from '../../api'
import type { Ended as EndedByRule } from '../playout/api'
import { day } from '../training/api'

export type Result = 'win' | 'draw' | 'loss'

interface Shared {
  /** Its address. */
  key: string
  goal: 'win' | 'draw'
  color: Color
  fen: string
  /** The move it starts at. */
  ply: number
  /** When it comes back, as YYYY-MM-DD. Null until it's tried. */
  next_due: string | null
  /** How the last try went. */
  kept: boolean | null
}

/** One to know by heart. */
export interface KnownEndgame extends Shared {
  name: string
  group: string
}

/** From a game of mine, where I gave the result away. */
export interface OwnEndgame extends Shared {
  game_id: number
  white: string | null
  black: string | null
  time_class: TimeClass | null
  date_played: string | null
  time_left: number | null
  last_move: string | null
}

export type Endgame = KnownEndgame | OwnEndgame

export interface Endgames {
  endgames: Endgame[]
  /** The key of the one to play now. Null when nothing is due or new. */
  next: string | null
  /** Positions from my games that still have to be looked up. */
  to_check: number
  /** How far today's session is. */
  session: { done: number; total: number }
}

export type Ended =
  | 'finished' | 'held' | 'slipped'
  | Extract<EndedByRule, 'checkmate' | 'stalemate' | 'repetition' | 'fifty moves' | 'material'>

export interface Answer {
  /** For me, after my move. */
  result: Result
  /** Whether the result I'm playing for is still there. */
  kept: boolean
  /** After a move that slipped, it's what punishes it. */
  reply: string | null
  ended: Ended | null
  /** The same move I played in the game. */
  original: boolean
  /** Only once it ended. */
  next_due: string | null
  /** What to remember. Only at the end, and only for the known ones. */
  idea: string | null
}

export interface Shown {
  /** Every move that keeps the result, best first. */
  moves: string[]
  next_due: string
  idea: string | null
}

export async function getEndgames(): Promise<Endgames> {
  return (await request(`/api/endgames?${day()}`)).json()
}

/** Looks up one more position from my games. */
export async function checkOne(): Promise<{ to_check: number }> {
  return (await request('/api/endgames/check', {})).json()
}

/** `moves` is everything played from the start of the endgame, both sides. */
export async function sendMove(key: string, moves: string[]): Promise<Answer> {
  return (await request(`/api/endgames/move?${day()}`, { key, moves })).json()
}

/** Counts as giving the result away. */
export async function showMoves(key: string, moves: string[]): Promise<Shown> {
  return (await request(`/api/endgames/show?${day()}`, { key, moves })).json()
}
