import { request } from '../../api'
import type { Color } from '../../api'
import { day } from '../training/api'

/** One of my positions to ask the move of. */
export interface Ask {
  /** How many moves of the line come before it. */
  ply: number
  position: string
  move: string
  san: string
  /** Never played right before, so it's shown first. */
  fresh: boolean
  /** Other moves that are fine here, as far as my analyzed games know. */
  good: string[]
  /** My newest game that got here, if I played something else. */
  slip: { id: number; ply: number; san: string; at: string } | null
}

/** A line to play through. It ends with the last move that is asked. */
export interface Run {
  color: Color
  name: string | null
  /** UCI, from the start. */
  moves: string[]
  asks: Ask[]
}

export interface Drills {
  /** Moves in the whole repertoire, and in this filter. */
  all: number
  total: number
  due: number
  fresh: number
  /** When the next one comes back after today, as YYYY-MM-DD. */
  next_due: string | null
  openings: { color: Color; name: string; line: string[] }[]
  /** How far today's session is. */
  session: { done: number; total: number }
  runs: Run[]
}

/** `more` goes on past the daily limit. */
export async function getDrills(filter: string, more: boolean): Promise<Drills> {
  const query = day()
  for (const [key, value] of new URLSearchParams(filter)) query.set(key, value)
  if (more) query.set('more', 'true')
  return (await request(`/api/drills?${query}`)).json()
}

/** `played` is null if I asked to see the move. Only the first try of a day counts. */
export async function saveTry(ask: Ask, played: string | null): Promise<{ next_due: string }> {
  const { position, move } = ask
  return (await request(`/api/drills/tries?${day()}`, { position, move, played })).json()
}
