import type { TimeClass } from '../../api'
import type { GameFilters } from './api'

/** In the order they're shown. */
export const TYPES: TimeClass[] = ['bullet', 'blitz', 'rapid', 'classical', 'daily']
const RESULTS = ['won', 'lost', 'lost-on-time', 'draw'] as const
const LONGEST = 100 // the server takes no more

export const NO_FILTERS: GameFilters = {
  search: '',
  timeClass: null,
  result: null,
  unreviewed: false,
}

/** The game list's address: "#/?search=caro&result=lost". */
export function listLink({ search, timeClass, result, unreviewed }: GameFilters): string {
  const query = new URLSearchParams()
  if (search) query.set('search', search)
  if (timeClass) query.set('type', timeClass)
  if (result) query.set('result', result)
  if (unreviewed) query.set('reviewed', 'no')
  const text = query.toString()
  return text ? `#/?${text}` : '#/'
}

/** Leaves out anything it doesn't know, so an odd address still shows games. */
export function filtersFrom(hash: string): GameFilters {
  const start = hash.indexOf('?')
  const query = new URLSearchParams(start < 0 ? '' : hash.slice(start + 1))
  return {
    search: (query.get('search') ?? '').slice(0, LONGEST).trim(),
    timeClass: TYPES.find((name) => name === query.get('type')) ?? null,
    result: RESULTS.find((name) => name === query.get('result')) ?? null,
    unreviewed: query.get('reviewed') === 'no',
  }
}

export const isFiltered = (filters: GameFilters): boolean => listLink(filters) !== '#/'
