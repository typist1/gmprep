/** Which puzzles to practice. The same names are used in the address and by the server. */
export interface PuzzleFilter {
  practice?: string
  time_class?: string
  color?: string
  /** YYYY-MM-DD */
  since?: string
  /** The first four FEN fields of a position the game went through. */
  position?: string
  max_ply?: string
}

const KEYS = ['practice', 'time_class', 'color', 'since', 'position', 'max_ply'] as const

const PRACTICE: Record<string, { name: string; hint?: boolean }> = {
  'low-time': { name: 'low on time' },
  'long-think': { name: 'long thinks' },
  opening: { name: 'openings' },
  middlegame: { name: 'middlegames' },
  endgame: { name: 'endgames' },
  // Knowing these gives something away about the answer.
  chances: { name: 'missed chances', hint: true },
  ahead: { name: 'winning positions', hint: true },
  behind: { name: 'worse positions', hint: true },
  obvious: { name: 'obvious mistakes', hint: true },
  subtle: { name: 'subtle mistakes', hint: true },
  hanging: { name: 'free pieces', hint: true },
  fork: { name: 'forks', hint: true },
  pin: { name: 'pins and skewers', hint: true },
  discovered: { name: 'discovered attacks', hint: true },
  defender: { name: 'removing the defender', hint: true },
  trapped: { name: 'trapped pieces', hint: true },
  mate: { name: 'mates in 3 or less', hint: true },
  promotion: { name: 'promotions', hint: true },
}

/** "?practice=low-time&color=white", or nothing without a filter. */
export function filterQuery(filter: PuzzleFilter): string {
  const query = new URLSearchParams()
  for (const key of KEYS) {
    const value = filter[key]
    if (value) query.set(key, value)
  }
  const text = query.toString()
  return text && `?${text}`
}

/** The address of a practice session, for links from other pages. */
export const practiceLink = (filter: PuzzleFilter): string => `#/puzzles${filterQuery(filter)}`

export function filterFrom(hash: string): PuzzleFilter {
  const start = hash.indexOf('?')
  const query = new URLSearchParams(start < 0 ? '' : hash.slice(start + 1))
  const filter: PuzzleFilter = {}
  for (const key of KEYS) {
    const value = query.get(key)
    if (value) filter[key] = value
  }
  return filter
}

export const isFiltered = (filter: PuzzleFilter): boolean => filterQuery(filter) !== ''

/** What is being practiced, without giving anything away before the answer. */
export function filterName(filter: PuzzleFilter, answered: boolean): string {
  const practice = filter.practice ? PRACTICE[filter.practice] : undefined
  if (practice) return practice.hint && !answered ? 'from Insights' : practice.name
  if (filter.position) return 'one of your openings'
  return 'some of your puzzles'
}
