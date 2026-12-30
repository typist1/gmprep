import { describe, expect, it } from 'vitest'
import type { Openings } from '../features/openings/api'
import { START, addressOf, leftAt, moveNumber, pawns, placeFrom, positionOf, sinceDay } from './walk'

describe('address', () => {
  it('survives a round trip', () => {
    const place = {
      color: 'black' as const, moves: ['e2e4', 'c7c5'], type: 'blitz' as const, days: 30,
    }
    expect(addressOf(place)).toBe('#/openings/black/e2e4-c7c5?type=blitz&days=30')
    expect(placeFrom(addressOf(place))).toEqual({ ...place, cut: false })
  })

  it('starts as White without filters', () => {
    const start = { color: 'white', moves: [], type: null, days: null, cut: false }
    expect(placeFrom('#/openings')).toEqual(start)
    expect(placeFrom('#/openings/purple?type=chess&days=-3')).toEqual(start)
  })

  it('stops before a move that cannot be played', () => {
    for (const bad of ['e2e4-e2e4-c7c5', 'e2e4-nonsense', 'e2e4-']) {
      expect(placeFrom(`#/openings/white/${bad}`)).toMatchObject({ moves: ['e2e4'], cut: true })
    }
  })
})

it('compares positions without move counters', () => {
  expect(positionOf(START)).toBe('rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -')
})

it('finds where a line leaves the games', () => {
  const e4 = { uci: 'e2e4', games: 2 }
  const data = { positions: { [positionOf(START)]: { moves: [e4] } } } as unknown as Openings
  expect(leftAt(data, [START, 'a b c d', 'e f g h'], ['e2e4', 'c7c5'])).toEqual({ at: 0, move: e4 })
  expect(leftAt(data, [START, 'a b c d'], ['d2d4'])).toEqual({ at: 0, move: null })
})

it('writes numbers, dates and costs', () => {
  expect([moveNumber(1), moveNumber(2), moveNumber(7)]).toEqual(['1. ', '1... ', '4. '])
  expect(sinceDay(30, new Date(2026, 0, 10, 23))).toBe('2025-12-11')
  expect(sinceDay(null)).toBeNull()
  expect([1.04, 0.56, 10].map(pawns)).toEqual([
    'about 1 pawn', 'about 0.6 pawns', 'about 10 or more pawns',
  ])
})
