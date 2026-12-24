import { readLines, request } from '../api'
import type { Color, Label, Site, TimeClass } from '../api'
import type { Position } from '../openings/api'

export interface Opponent {
  id: number
  site: Site
  username: string
  /** The way they write it. */
  name: string
  fetched_at: string
  games: number
}

/** Always from the side of whoever's games they are. */
export interface Tally {
  games: number
  won: number
  lost: number
  draw: number
}

export interface PrepMove extends Tally {
  uci: string
  san: string
  /** How many of the user's games had it here. */
  mine: number
  /** Set if it was the user's move and one of those games is analyzed. */
  label: Label | null
}

export interface PrepPosition extends Tally {
  name: string | null
  /** From the user's own analyzed games. */
  eval: Position['eval']
  mine: Tally
  moves: PrepMove[]
  /** Keys of `games`, newest first. */
  newest: number[]
}

/** A position that is likely to come up, where the user isn't ready. */
export interface ToPrepare {
  line: string[]
  name: string | null
  /** How often it should come up, from 0 to 1. */
  chance: number
  /** How many of their games had it. */
  games: number
  /** The user's games that had it, and how many of those had a bad move there. */
  met: number
  bad: number
}

export interface Change {
  line: string[]
  time_class: TimeClass
  /** Out of their `recent` newest games there, and out of the `older` ones. */
  times: number
  recent: number
  before: number
  older: number
}

export interface TheirOpening extends Tally {
  name: string
  line: string[]
  /** Only if it's clearly more than chance. */
  stands_out: 'better' | 'worse' | null
}

export interface Prep {
  opponent: Opponent
  total: number
  time_classes: TimeClass[]
  met: {
    id: number
    color: Color
    outcome: 'won' | 'lost' | 'draw'
    time_class: TimeClass | null
    date_played: string | null
    opening_name: string | null
  }[]
  likely: { line: string[]; games: number } | null
  prepare: ToPrepare[]
  changes: Change[]
  openings: TheirOpening[]
  on_time: { time_class: TimeClass; lost: number; on_time: number }[]
  /** By their first four FEN fields. */
  positions: { [position: string]: PrepPosition | undefined }
  /** The user's most played good move in a position. */
  usual: { [position: string]: string | undefined }
  games: {
    [id: number]: {
      url: string
      outcome: 'won' | 'lost' | 'draw'
      rival_rating: number | null
      time_class: TimeClass
      played: string
    }
  }
}

export async function getOpponents(): Promise<Opponent[]> {
  return (await request('/api/opponents')).json()
}

export async function removeOpponent(id: number): Promise<void> {
  await request(`/api/opponents/${id}/remove`, {})
}

export async function getPrep(path: string): Promise<Prep> {
  return (await request(path)).json()
}

type FetchEvent =
  | { type: 'progress'; games: number }
  | { type: 'notice'; message: string }
  | { type: 'error'; message: string }
  | { type: 'done'; id: number }

/** Gets a player's games, new or again. Resolves to the opponent's id. */
export async function fetchOpponent(
  site: Site,
  username: string,
  onProgress: (text: string) => void,
): Promise<number> {
  const response = await request('/api/opponents', { site, username })
  let id = 0
  let failure = 'Getting their games was cut off. Try again.'
  try {
    await readLines<FetchEvent>(response, (event) => {
      if (event.type === 'progress') onProgress(`Getting their games: ${event.games} so far`)
      else if (event.type === 'notice') onProgress(event.message)
      else if (event.type === 'error') failure = event.message
      else id = event.id
    })
  } catch {
    // The message above says it.
  }
  if (!id) throw new Error(failure)
  return id
}
