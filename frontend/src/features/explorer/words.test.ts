import { describe, expect, it } from 'vitest'
import { queryOf } from './api'
import { gamesText, newReplies, percent, resultsFor } from './words'

const move = (uci: string, white: number, draw: number, black: number) => ({ uci, san: uci, white, draw, black })

describe('numbers of other players', () => {
  it('rounds shares without hiding rare moves', () => {
    expect(percent(45, 100)).toBe('45%')
    expect(percent(1, 1000)).toBe('<1%')
    expect(percent(0, 1000)).toBe('0%')
    expect(percent(0, 0)).toBe('0%')
  })

  it('writes game counts short', () => {
    expect(gamesText(1)).toBe('1 game')
    expect(gamesText(0)).toBe('0 games')
    expect(gamesText(987)).toBe('987 games')
    expect(gamesText(2997412)).toBe('3 million games')
  })

  it("takes the user's side", () => {
    expect(resultsFor(move('e2e4', 50, 30, 20), 'white')).toEqual({ won: '50%', lost: '20%', draw: '30%' })
    expect(resultsFor(move('e2e4', 50, 30, 20), 'black')).toEqual({ won: '20%', lost: '50%', draw: '30%' })
    expect(resultsFor(move('e2e4', 19, 0, 0), 'white')).toBeNull()
  })

  it('adds only common replies that are not in the table yet', () => {
    const moves = [move('e7e5', 50, 0, 0), move('c7c5', 40, 0, 0), move('a7a6', 1, 0, 0)]
    expect(newReplies(moves, 1000, ['e7e5']).map(({ uci }) => uci)).toEqual(['c7c5'])
  })
})

it('asks for a game type only when it matters', () => {
  expect(queryOf('similar', 'blitz')).toBe('players=similar&time_class=blitz')
  expect(queryOf('masters', 'blitz')).toBe('players=masters')
})
