import { expect, it } from 'vitest'
import { lastMoves, myPlies } from '../choices'
import { describeLine } from '../tree'
import { START, positionOf } from '../walk'

const steps = describeLine(START, ['e2e4', 'e7e5', 'g1f3', 'b8c6'])

it('knows which moves on a line are mine', () => {
  expect(myPlies(steps, 'white').map(({ ply, san }) => [ply, san])).toEqual([[1, 'e4'], [3, 'Nf3']])
  const black = myPlies(steps, 'black')
  expect(black.map(({ ply, san }) => [ply, san])).toEqual([[2, 'e5'], [4, 'Nc6']])
  expect(black[0].position).toBe(positionOf(steps[0].fen))
})

it('writes the end of a line', () => {
  expect(lastMoves(['e2e4'])).toBe('1. e4')
  expect(lastMoves(['e2e4', 'e7e5'])).toBe('1. e4 e5')
  expect(lastMoves(['e2e4', 'e7e5', 'g1f3'])).toBe('1... e5 2. Nf3')
  expect(lastMoves(['e2e4', 'e7e5', 'g1f3'], 99)).toBe('1. e4 e5 2. Nf3')
})
