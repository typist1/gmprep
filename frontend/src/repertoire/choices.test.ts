import { expect, it } from 'vitest'
import { START, positionOf } from '../openings/walk'
import { describeLine } from '../review/tree'
import { changesTo, importNote, lastMoves, myPlies } from './choices'

const steps = describeLine(START, ['e2e4', 'e7e5', 'g1f3', 'b8c6'])

it('knows which moves on a line are mine', () => {
  expect(myPlies(steps, 'white').map(({ ply, san }) => [ply, san])).toEqual([[1, 'e4'], [3, 'Nf3']])
  const black = myPlies(steps, 'black')
  expect(black.map(({ ply, san }) => [ply, san])).toEqual([[2, 'e5'], [4, 'Nc6']])
  expect(black[0].position).toBe(positionOf(steps[0].fen))
})

it('says what saving a line changes', () => {
  const mine = myPlies(steps, 'white')
  expect(changesTo(mine, {}).changes).toHaveLength(2)
  const { changes, replaced } = changesTo(mine, { [mine[0].position]: 'd2d4' })
  expect(changes).toHaveLength(2)
  expect(replaced).toMatchObject([{ san: 'e4', old: 'd4' }])
  const saved = { [mine[0].position]: 'e2e4', [mine[1].position]: 'g1f3' }
  expect(changesTo(mine, saved).changes).toEqual([])
})

it('writes the end of a line', () => {
  expect(lastMoves(['e2e4'])).toBe('1. e4')
  expect(lastMoves(['e2e4', 'e7e5'])).toBe('1. e4 e5')
  expect(lastMoves(['e2e4', 'e7e5', 'g1f3'])).toBe('1... e5 2. Nf3')
  expect(lastMoves(['e2e4', 'e7e5', 'g1f3'], 99)).toBe('1. e4 e5 2. Nf3')
})

it('says what an import did', () => {
  const nothing = { before: [], different: 0, left_out: 0, others: 0, unreadable: 0 }
  expect(importNote(nothing)).toBe('Nothing new to add.')
  const before = [{ position: 'x', move: null }]
  expect(importNote({ ...nothing, before, different: 1, left_out: 3 })).toBe(
    'Added 1 move. You kept your own move in 1 position. 3 moves after a different choice were left out.',
  )
})
