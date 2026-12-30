import { request } from '../../api'
import type { Color, TimeClass } from '../../api'

/** `similar` are Lichess players about as strong as the user. */
export type Players = 'masters' | 'similar'

/** Games with one move, by result. */
export interface OthersMove {
  uci: string
  san: string
  white: number
  draw: number
  black: number
}

export interface Answer {
  /** Whose games these are, in words. */
  who: string
  games: number
  /** The 12 most played at most, most played first. */
  moves: OthersMove[]
}

/** A common reply without an answer that the user's games hardly ever had. */
export interface UnmetReply {
  /** UCI, up to and including the reply. */
  line: string[]
  name: string | null
  /** It comes up in 1 of this many games, if the user keeps to their lines. */
  one_in: number
  met: number
}

export interface Unmet {
  who: string
  replies: UnmetReply[]
  /** Positions to look up before the list is complete. */
  missing: string[]
}

export async function getAnswer(
  position: string, players: Players, type: TimeClass | null,
): Promise<Answer> {
  return (await request(`/api/explorer?${new URLSearchParams({ position })}&${queryOf(players, type)}`)).json()
}

export async function getUnmet(color: Color, players: Players, type: TimeClass | null): Promise<Unmet> {
  return (await request(`/api/explorer/unmet?color=${color}&${queryOf(players, type)}`)).json()
}

/** The game type only changes who is similar. */
export function queryOf(players: Players, type: TimeClass | null): string {
  const query = new URLSearchParams({ players })
  if (type && players === 'similar') query.set('time_class', type)
  return query.toString()
}
