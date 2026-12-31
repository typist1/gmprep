import { request } from '../../api'
import type { Judgement, ReviewMove } from '../../api'
import type { Game } from '../games/api'

export interface ReviewGame extends Omit<Game, 'blunders' | 'mistakes' | 'ply_count'> {
  error: string | null
  /** Whether the worker is on this game right now. */
  analyzing: boolean
  /** Whether it's on any game. */
  working: boolean
  moves: ReviewMove[]
}

export async function getGame(id: number): Promise<ReviewGame> {
  return (await request(`/api/games/${id}`)).json()
}

export async function prioritizeGame(id: number): Promise<void> {
  await request(`/api/games/${id}/prioritize`, {})
}

export async function markReviewed(id: number, reviewed: boolean): Promise<void> {
  await request(`/api/games/${id}/reviewed`, { reviewed })
}

export async function tryMove(gameId: number, ply: number, move: string): Promise<Judgement> {
  return (await request(`/api/games/${gameId}/mistakes/${ply}/try`, { move })).json()
}
