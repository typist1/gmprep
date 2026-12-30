import { request } from '../../api'
import type { Color, Site, TimeClass } from '../../api'

export interface Game {
  id: number
  source: Site | 'pgn'
  url: string | null
  white: string | null
  black: string | null
  white_rating: number | null
  black_rating: number | null
  result: Color | 'draw'
  ended: string | null
  date_played: string | null
  base_time: number | null
  increment: number | null
  time_class: TimeClass | null
  rated: boolean | null
  opening_code: string | null
  opening_name: string | null
  ply_count: number
  status: 'pending' | 'first' | 'second' | 'failed'
  white_accuracy: number | null
  black_accuracy: number | null
  /** The user's own. */
  blunders: number
  mistakes: number
  inaccuracies: number
  color: Color
  reviewed: boolean
}

export interface AnalysisProgress {
  /** Waiting for step 1, where every move gets an eval. */
  pending: number
  /** Done with step 1. */
  analyzed: number
  /** Done with step 2 too, where the user's mistakes get a deeper look. */
  checked: number
  failed: number
  moves_total: number
  moves_done: number
  /** Whether the worker has been busy in the last two minutes. */
  working: boolean
}

export interface GameFilters {
  /** Words from the opponent's name or the opening. */
  search: string
  timeClass: TimeClass | null
  result: 'won' | 'lost' | 'lost-on-time' | 'draw' | null
  /** Only games that aren't reviewed yet. */
  unreviewed: boolean
}

export interface GamePage {
  /** Games that match the filters. */
  total: number
  /** Everything the user has, whatever the filters are. */
  all_games: number
  time_classes: TimeClass[]
  games: Game[]
}

export async function getGames(
  filters: GameFilters,
  offset: number,
  limit = 50,
): Promise<GamePage> {
  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) })
  if (filters.timeClass) query.set('time_class', filters.timeClass)
  if (filters.result) query.set('result', filters.result)
  if (filters.unreviewed) query.set('unreviewed', 'true')
  if (filters.search) query.set('search', filters.search)
  return (await request(`/api/games?${query}`)).json()
}

export async function getAnalysis(): Promise<AnalysisProgress> {
  return (await request('/api/analysis')).json()
}
