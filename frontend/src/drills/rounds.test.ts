import { describe, expect, it } from 'vitest'
import type { Ask, Run } from './api'
import { againFor, filterIn, filterOf, roundsOf, startOf } from './rounds'

const LINE = ['e2e4', 'e7e5', 'g1f3', 'b8c6', 'f1b5', 'a7a6', 'b5a4', 'g8f6', 'e1g1', 'f8e7', 'f1e1']

const ask = (ply: number, fresh = false): Ask => ({
  ply, position: `after ${ply}`, move: LINE[ply], san: '', fresh, good: [], slip: null,
})
const run = (...asks: Ask[]): Run => ({ color: 'white', name: null, moves: LINE.slice(0, 7), asks })
const brief = (round: { moves: string[]; asks: { ply: number; show: boolean; counts: boolean }[] }) => [
  round.moves.length,
  ...round.asks.map(({ ply, show, counts }) => `${ply}${show ? ' shown' : ''}${counts ? ' counts' : ''}`),
]

describe('rounds', () => {
  it('shows new moves first and then asks only those', () => {
    const rounds = roundsOf([run(ask(2, true), ask(4, true), ask(6)), run(ask(6))])
    expect(rounds.map(brief)).toEqual([
      [7, '2 shown', '4 shown', '6 counts'],
      [5, '2 counts', '4 counts'],
      [7, '6 counts'],
    ])
  })

  it('asks missed moves again without counting them', () => {
    const [round] = roundsOf([run(ask(2), ask(4), ask(6))])
    expect(brief(againFor(round, ['after 4'])!)).toEqual([5, '4'])
    expect(againFor(round, [])).toBeNull()
  })

  it('starts where the last line went another way', () => {
    const [round] = roundsOf([run(ask(6))])
    expect(startOf(round, [])).toBe(0)
    expect(startOf(round, ['e2e4', 'e7e5', 'g1f3', 'd7d6', 'd2d4'])).toBe(3)
    // The same line again: only the opponent's last move is played.
    expect(startOf(round, LINE)).toBe(5)
    expect(startOf(roundsOf([run(ask(0))])[0], LINE)).toBe(0)
    const [deep] = roundsOf([{ ...run(ask(10)), moves: LINE }])
    expect(startOf(deep, [])).toBe(2)
  })

  it('keeps the filter in the address', () => {
    expect(filterIn('#/drills')).toBe('')
    expect(filterIn('#/drills?session=1')).toBe('')
    expect(filterIn(`#/drills${filterOf('black', ['e2e4', 'c7c5'])}`)).toBe('?color=black&at=e2e4-c7c5')
    expect(filterIn('#/drills?color=white')).toBe('?color=white')
    expect(filterIn('#/drills?color=red&at=e2e4')).toBe('')
  })
})
