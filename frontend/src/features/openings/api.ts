import { request } from '../../api'
import type { Color, Label, TimeClass } from '../../api'

/** How games went. "Checked" ones are analyzed, so only they can have a mistake. */
export interface Results {
  games: number
  won: number
  lost: number
  draw: number
  checked: number
  /** Checked games with a mistake or blunder of the user's from here to move 15. */
  games_with_mistake: number
}

export interface Opening extends Results {
  color: Color
  name: string
  puzzles: number
  /** UCI moves to the opening's position. */
  line: string[]
}

export interface PlayedMove extends Results {
  uci: string
  san: string
  /** Null when no game with it is analyzed yet, and so is the cost. */
  label: Label | null
  /** In pawns, for whoever played it. */
  cost: number | null
  /** The newest game that went this way. */
  newest: number
}

export interface Position extends Results {
  name: string | null
  puzzles: number
  /** From White's side. */
  eval: { cp: number | null; mate: number | null; win: number } | null
  better: { line: string[]; cp: number | null; mate: number | null } | null
  moves: PlayedMove[]
  /** Game ids, newest first, and how many plies each took to get here. */
  visits: [id: number, ply: number][]
}

export interface Repeat {
  name: string | null
  line: string[]
  times: number
  games: number
  moves: { san: string; label: Label; games: number; cost: number }[]
}

export interface OpeningGame {
  opponent: string | null
  outcome: 'won' | 'lost' | 'draw'
  time_class: TimeClass | null
  date_played: string | null
  checked: boolean
  /** The user's own mistakes and blunders up to move 15. */
  mistakes: { ply: number; san: string; label: Label }[]
}

export interface Openings {
  /** Everything the user has, whatever the filters are. */
  all_games: number
  time_classes: TimeClass[]
  /** Games that match the filters. */
  total: number
  openings: (Opening & { variations: Opening[] })[]
  repeats: Repeat[]
  /** The ones 2 or more games reached, by their first four FEN fields. */
  positions: { [position: string]: Position | undefined }
  games: { [id: number]: OpeningGame }
}

export interface OpeningFilter {
  color: Color
  timeClass: TimeClass | null
  /** YYYY-MM-DD */
  since: string | null
}

/** Also the name this filter's answer is remembered by. */
export function openingsPath({ color, timeClass, since }: OpeningFilter): string {
  const query = new URLSearchParams({ color })
  if (timeClass) query.set('time_class', timeClass)
  if (since) query.set('since', since)
  return `/api/openings?${query}`
}

/** `today` is the user's own date, which decides the puzzles that are due. */
export async function getOpenings(path: string, today: string): Promise<Openings> {
  return (await request(`${path}&today=${today}`)).json()
}
