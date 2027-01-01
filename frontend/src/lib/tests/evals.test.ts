import { describe, expect, it } from 'vitest'
import type { ReviewMove } from '../../api'
import { barText, clockAt, clockText, evalText, finishedReview, mistakePlies, phaseStarts, savedEval, spentText } from '../evals'

function move(ply: number, changes: Partial<ReviewMove>): ReviewMove {
  return {
    ply,
    color: ply % 2 ? 'white' : 'black',
    san: '',
    uci: '',
    clock_seconds: null,
    time_spent: null,
    cp_before: null,
    mate_before: null,
    cp_after: null,
    mate_after: null,
    best_move: null,
    win_before: null,
    win_after: null,
    win_lost: null,
    phase: null,
    label: null,
    top_moves: null,
    punishing_line: null,
    clarity: null,
    tactics: { missed: null, allowed: null },
    ...changes,
  }
}

describe('evals', () => {
  it('knows when a game has been reviewed', () => {
    const moves = [
      move(1, { label: 'blunder' }), move(2, { label: 'mistake' }),
      move(3, { label: 'inaccuracy' }), move(4, { label: 'good' }),
    ]
    expect(finishedReview(moves, 'white', 3, new Set([1]))).toBe(false)
    expect(finishedReview(moves, 'white', 0, new Set([1, 3]))).toBe(true)
    expect(finishedReview(moves, 'white', 4, new Set())).toBe(true)
    expect(finishedReview([move(1, {}), move(2, {})], 'white', 1, new Set())).toBe(false)
  })

  it('writes scores', () => {
    const text = (cp: number | null, mate: number | null = null) => evalText({ cp, mate })
    expect([text(135), text(-40), text(-4), text(null, 3), text(null, -2), text(null, 0)]).toEqual([
      '+1.4', '−0.4', '0.0', 'M3', '−M2', '#',
    ])
  })

  it('keeps eval bar text short', () => {
    const text = (cp: number | null, mate: number | null = null) => barText({ cp, mate })
    expect([text(94), text(994), text(1240), text(-1500), text(null, -12), text(null, 0)]).toEqual([
      '+0.9', '+9.9', '+12', '−15', '−M12', '#',
    ])
  })

  it("turns the mover's win % into White's", () => {
    const moves = [
      move(1, { cp_before: 20, win_before: 52, cp_after: 30, win_after: 53 }),
      move(2, { cp_before: 30, win_before: 47, cp_after: -100, win_after: 59 }),
      move(3, {}),
    ]
    expect(savedEval(moves, 0)).toEqual({ cp: 20, mate: null, win: 52 })
    expect(savedEval(moves, 1)?.win).toBe(53)
    expect(savedEval(moves, 2)?.win).toBe(41)
    expect(savedEval(moves, 3)).toBeNull()
    expect(savedEval([], 0)).toBeNull()
  })

  it('finds where each phase starts', () => {
    const phases = ['opening', 'opening', 'middlegame', 'endgame', 'endgame'] as const
    const moves = phases.map((phase, index) => move(index + 1, { phase }))
    // A phase starts at the position its first move was played from.
    expect(phaseStarts(moves)).toEqual([
      { phase: 'opening', ply: 0 }, { phase: 'middlegame', ply: 2 }, { phase: 'endgame', ply: 3 },
    ])
    expect(phaseStarts([move(1, {})])).toEqual([])
  })

  it('finds only my mistakes', () => {
    const moves = [
      move(1, { label: 'blunder' }), move(2, { label: 'blunder' }),
      move(3, { label: 'good' }), move(5, { label: 'inaccuracy' }), move(7, {}),
    ]
    expect(mistakePlies(moves, 'white')).toEqual([1, 5])
  })

  it('shows clocks', () => {
    const moves = [move(1, { clock_seconds: 59 }), move(2, { clock_seconds: 58 })]
    expect(clockAt(moves, 0, 'white', 60)).toBe(60)
    expect(clockAt(moves, 1, 'white', 60)).toBe(59)
    expect(clockAt(moves, 1, 'black', 60)).toBe(60)
    expect(clockAt([move(1, {})], 0, 'white', 60)).toBeNull()
    expect([605, 3725, 9.87, null].map(clockText)).toEqual(['10:05', '1:02:05', '0:09.8', 'No clock data'])
    expect([2.34, 45.2, 119.8, null].map(spentText)).toEqual(['2.3s', '45s', '2m 0s', 'No clock data'])
  })
})
