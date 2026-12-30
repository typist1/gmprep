import { describe, expect, it } from 'vitest'
import type { GameFilters } from '../../api'
import { filtersFrom, isFiltered, listLink, NO_FILTERS } from './filters'

describe('game list filters', () => {
  it('survive the address', () => {
    const filters: GameFilters = {
      search: 'a&b=c 100% #1 Grünfeld',
      timeClass: 'blitz',
      result: 'lost-on-time',
      unreviewed: true,
    }
    expect(filtersFrom(listLink(filters))).toEqual(filters)
    expect(listLink({ ...NO_FILTERS, result: 'won' })).toBe('#/?result=won')
  })

  it('are empty for a plain or odd address', () => {
    for (const hash of ['', '#/', '#/?', '#/?type=chess960&result=toString&reviewed=yes&search=+']) {
      expect(filtersFrom(hash)).toEqual(NO_FILTERS)
    }
    expect(listLink(NO_FILTERS)).toBe('#/')
    expect([isFiltered(NO_FILTERS), isFiltered({ ...NO_FILTERS, search: 'x' })]).toEqual([false, true])
  })

  it('never ask for a longer search than the server takes', () => {
    expect(filtersFrom(`#/?search=${'x'.repeat(500)}`).search).toHaveLength(100)
  })
})
