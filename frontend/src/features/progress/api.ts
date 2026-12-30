import { request } from '../../api'
import { day } from '../training/api'

/** Games with one time control, on one account. */
export interface Kind {
  key: string
  name: string
  games: number
}

/** One group of games. Days are YYYY-MM-DD and rates are 0 to 1. */
export interface Point {
  from: string
  to: string
  count: number
  of: number
  rate: number
  /** How far luck alone could move it. */
  low: number
  high: number
}

export interface Measure {
  key: string
  title: string
  headline: string
  about: string
  note: string | null
  /** What the rate is out of, after "in 100". */
  unit: string
  points: Point[]
}

export interface Rating {
  /** The last rating of each day with games. */
  days: { day: string; rating: number }[]
  /** From lowest to highest within a usual group. Null before the first full one. */
  swing: number | null
}

export interface Week {
  /** Its Monday. */
  start: string
  days: number
  amounts: Record<string, number>
}

export interface Practice {
  days: number
  last_28: number
  first: string | null
  weeks: Week[]
  /** `learned` ones were right three times in a row. */
  puzzles: { tried: number; learned: number }
}

export interface Progress {
  kinds: Kind[]
  kind: string | null
  /** How many games are in a group, and how many are missing for the next one. */
  group: number
  to_next: number
  rating: Rating | null
  measures: Measure[]
  practice: Practice
}

export async function getProgress(kind: string): Promise<Progress> {
  const query = day()
  if (kind) query.set('kind', kind)
  return (await request(`/api/progress?${query}`)).json()
}
