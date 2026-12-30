import { request } from '../../api'
import type { Color, TimeClass } from '../../api'
import type { PuzzleFilter } from '../puzzles/filter'

export interface Bar {
  name: string
  /** The one the section is about. */
  main: boolean
  /** Whether there are enough moves to show a rate. */
  enough: boolean
  games: number
  moves: number
  /** Mistakes and blunders together. */
  bad: number
  blunders: number
}

export interface BarGroup {
  title: string
  bars: Bar[]
}

/** The usual time left after a move number, over the games where both clocks are known. */
export interface PacePoint {
  move: number
  games: number
  you: number
  them: number
}

export interface Part {
  name: string
  count: number
}

/** A set of puzzles to practice. `ready` ones are due or new today. */
export interface PracticeSet {
  practice: string
  total: number
  ready: number
}

export interface OpeningCount {
  color: Color
  name: string
  games: number
  won: number
  lost: number
  draw: number
  /** UCI moves. */
  line: string[]
}

/** How many puzzles are about one kind of tactic. */
export interface TacticCount {
  name: string
  missed: number
  allowed: number
  practice: PracticeSet
}

export interface Section {
  key: string
  title: string
  headline: string
  /** Which moves it covers. */
  about: string
  note: string | null
  /** The weakness that stands out most. At most one section. */
  lead: boolean
  groups: BarGroup[]
  pace: PacePoint[]
  split: Part[]
  openings: OpeningCount[]
  tactics: TacticCount[]
  practice: PracticeSet[]
}

export interface Insights {
  /** Without any filters. */
  all_games: number
  time_class: TimeClass | 'all'
  /** The ones the user has games of, most played first. */
  time_classes: TimeClass[]
  games: {
    total: number
    checked: number
    failed: number
    first_played: string | null
    last_played: string | null
  }
  /** "mixed" when game types with different clocks are shown together. */
  clock: 'ok' | 'mixed' | 'none'
  sections: Section[]
}

export async function getInsights(today: string, filter: PuzzleFilter): Promise<Insights> {
  const query = new URLSearchParams({ today, ...filter })
  return (await request(`/api/insights?${query}`)).json()
}
