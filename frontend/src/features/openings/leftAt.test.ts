import { expect, it } from 'vitest'
import { START, positionOf } from '../../lib/walk'
import type { Openings } from './api'
import { leftAt } from './leftAt'

it('finds where a line leaves the games', () => {
  const e4 = { uci: 'e2e4', games: 2 }
  const data = { positions: { [positionOf(START)]: { moves: [e4] } } } as unknown as Openings
  expect(leftAt(data, [START, 'a b c d', 'e f g h'], ['e2e4', 'c7c5'])).toEqual({ at: 0, move: e4 })
  expect(leftAt(data, [START, 'a b c d'], ['d2d4'])).toEqual({ at: 0, move: null })
})
