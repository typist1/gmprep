import { expect, it } from 'vitest'
import type { Position, Result } from './api'
import { summary, verdictNow, verdictThen } from './round'

const position = (color: 'white' | 'black') => ({ color, time_spent: 30 }) as Position

/** `win` is White's, and the best move keeps 60 for the side to move. */
const result = (win: number | null, label: string | null, inGame = 'good') =>
  ({
    judgement: win === null ? null : { win, label, correct: label === null },
    answer: { label: inGame, win_lost: 12, best: { win: 60 } },
  }) as unknown as Result

it("says how a choice went from the user's side", () => {
  expect(verdictNow(position('white'), result(58, null))).toBe('a good move')
  expect(verdictNow(position('white'), result(20, 'blunder'))).toBe('a huge blunder')
  expect(verdictNow(position('black'), result(60, 'blunder'))).toBe('a blunder')
  expect(verdictNow(position('black'), result(null, null))).toBe('out of time')
  expect(verdictThen(result(null, null, 'mistake'))).toBe('a mistake')
})

it('counts a round', () => {
  const one = (found: Result, seconds: number) => ({
    position: position('white'), result: found, san: '', seconds,
  })
  expect(
    summary([
      one(result(58, null, 'mistake'), 5), one(result(20, 'blunder'), 10), one(result(null, null), 15),
    ]),
  ).toEqual({ good: 1, goodInGame: 2, ranOut: 1, seconds: 10, secondsInGame: 30 })
})
