import { expect, test } from 'vitest'
import { START, addressOf, placeFrom, positionOf } from '../openings/walk'
import { describeLine } from '../review/tree'
import type { Exploit, Prep, PrepMove, TheirMistake, ToPrepare } from './api'
import { inWords, odds, often, opener, plan, reason, tacticText } from './words'

const START_KEY = positionOf(START)
const move = (uci: string, san: string, games: number): PrepMove => ({
  uci, san, games, won: 0, lost: 0, draw: 0, mine: 0, label: null,
})

function prep(at: string, moves: PrepMove[], usual = {}): Prep {
  const games = moves.reduce((sum, one) => sum + one.games, 0)
  return { positions: { [at]: { games, moves } }, usual } as unknown as Prep
}

test('the odds never sound surer than they are', () => {
  expect(odds(0.9)).toBe('Almost every game')
  expect(odds(0.5)).toBe('About half the games')
  expect(odds(0.41)).toBe('About 1 in 2 games')
  expect(odds(0.34)).toBe('About 1 in 3 games')
  expect(odds(0.04)).toBe('About 1 in 25 games')
})

test('why a position is on the list', () => {
  const row = (met: number, bad: number) => reason({ met, bad, games: 3 } as ToPrepare)
  expect(row(0, 0)).toBe('New to you. Seen in 3 games of theirs.')
  expect(row(1, 1)).toMatch(/^You met it once\./)
  expect(row(2, 2)).toMatch(/^You went wrong all 2 times\./)
  expect(row(9, 4)).toMatch(/^You went wrong 4 of 9 times\./)
})

test('a line in words', () => {
  expect(inWords(['e2e4', 'c7c5', 'g1f3'])).toBe('1. e4 c5 2. Nf3')
})

test('as White it is about their answer to my first move, saved before usual', () => {
  const after = (uci: string) => positionOf(describeLine(START, [uci])[0].fen)
  const answers = [move('e7e5', 'e5', 10), move('c7c5', 'c5', 30), move('a7a6', 'a6', 1)]
  const data = prep(after('e2e4'), answers, { [START_KEY]: 'e2e4' })
  expect(opener(data, 'white', {})?.replaceAll('\u00a0', ' ')).toBe(
    'Against your 1. e4 they play 1... c5 in 30 of 41 games, and 1... e5 in 10.',
  )
  expect(opener(data, 'white', { [START_KEY]: 'd2d4' })).toBeNull()
  expect(opener(prep(START_KEY, [move('d2d4', 'd4', 5)]), 'black', {})?.replaceAll('\u00a0', ' ')).toBe(
    'They open with 1. d4 in 5 of 5 games.',
  )
})

test('the address keeps the opponent, the color and the line', () => {
  const place = placeFrom('#/opponents/12/black/e2e4-c7c5?type=rapid')
  expect(place).toMatchObject({ color: 'black', moves: ['e2e4', 'c7c5'], type: 'rapid' })
  expect(addressOf(place, 'opponents/12')).toBe('#/opponents/12/black/e2e4-c7c5?type=rapid')
  expect(placeFrom('#/opponents/12')).toMatchObject({ color: 'white', moves: [] })
})

test('how often they go wrong, and what it takes to get there', () => {
  expect(often({ times: 4, games: 4 } as TheirMistake)).toBe('All 4 times they were here')
  expect(often({ times: 2, games: 5 } as TheirMistake)).toBe('2 of the 5 times they were here')
  expect(plan({ chance: 0.2, other_plan: null, fits: true } as Exploit)).toBe('About 1 in 5 games. Fits the moves you play.')
  expect(plan({ chance: 0.2, other_plan: null, fits: false } as Exploit)).toBe('About 1 in 5 games if you play for it.')
  expect(often({ times: 2, games: 2 } as TheirMistake)).toBe('Both times they were here')
  expect(plan({ chance: 0.2, other_plan: { ply: 3, san: 'Nf3' } } as Exploit).replaceAll('\u00a0', ' ')).toBe(
    "About 1 in 5 games if you play 2. Nf3, which isn't your usual move.",
  )
})

test('names what a bad move allowed', () => {
  const allowed = { kind: 'fork', san: 'Nc7+', later: 0, pieces: ['king', 'rook'] } as const
  const mistake = { allowed: { ...allowed, pieces: ['king', 'rook'] }, missed: null } as unknown as TheirMistake
  expect(tacticText(mistake)).toBe('It allows a fork: Nc7+ attacks the king and the rook.')
  expect(tacticText(mistake, 'missed')).toBe('')
})
