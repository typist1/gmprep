import { describe, expect, it } from 'vitest'
import { filterFrom, filterName, filterQuery, isFiltered, practiceLink } from './filter'

describe('puzzle filter', () => {
  it('survives the address', () => {
    const filter = {
      practice: 'low-time',
      color: 'white',
      position: 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -',
      max_ply: '30',
    }
    expect(filterFrom(`#/puzzles/12${filterQuery(filter)}`)).toEqual(filter)
    expect(filterFrom(practiceLink({ practice: 'ahead' }))).toEqual({ practice: 'ahead' })
    expect(filterFrom('#/puzzles/12')).toEqual({})
    expect(filterFrom('#/puzzles?nonsense=1')).toEqual({})
    expect([isFiltered({}), isFiltered({ color: 'black' })]).toEqual([false, true])
    expect(practiceLink({})).toBe('#/puzzles')
  })

  it("doesn't give the answer away", () => {
    expect(filterName({ practice: 'low-time' }, false)).toBe('low on time')
    for (const practice of ['chances', 'ahead', 'obvious', 'subtle']) {
      expect(filterName({ practice }, false)).toBe('from Insights')
      expect(filterName({ practice }, true)).not.toBe('from Insights')
    }
  })
})
