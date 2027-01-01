import { describe, expect, it } from 'vitest'
import type { ReviewMove, Tactic } from '../../api'
import { clarityNote, consequence, praise, severity, tacticNote } from '../words'

function move(before: number, after: number, changes: Partial<ReviewMove> = {}): ReviewMove {
  return {
    ply: 1, color: 'white', san: '', uci: 'a2a3', clock_seconds: null, time_spent: null,
    cp_before: 0, mate_before: null, cp_after: 0, mate_after: null, best_move: 'e2e4',
    win_before: before, win_after: after, win_lost: Math.max(0, before - after), label: 'blunder', phase: null,
    top_moves: null, punishing_line: null, clarity: null, tactics: { missed: null, allowed: null }, ...changes,
  }
}

describe('words', () => {
  it('grades how bad it was', () => {
    expect([5, 9].map((lost) => severity('inaccuracy', lost))).toEqual(['a slight inaccuracy', 'an inaccuracy'])
    expect(severity('mistake', 12)).toBe('a mistake')
    expect([16, 25, 60].map((lost) => severity('blunder', lost))).toEqual([
      'a blunder', 'a big blunder', 'a huge blunder',
    ])
  })

  it('says what changed', () => {
    expect(consequence(move(80, 50), true)).toBe('You went from winning to about even.')
    expect(consequence(move(50, 10), false)).toBe('They went from about even to losing.')
    expect(consequence(move(98, 80), true)).toContain('still winning')
    expect(consequence(move(20, 5), true)).toContain('already losing')
  })

  it('reads mates from the right side', () => {
    const walked = { cp_after: null, mate_after: 3, color: 'black' } as const
    expect(consequence(move(50, 0, walked), true)).toBe('It walks into a forced mate.')
    const missed = { cp_before: null, mate_before: -2, color: 'black' } as const
    expect(consequence(move(100, 60, missed), true)).toBe('You had a forced mate and let it go.')
  })

  it('never shows a percentage', () => {
    for (let before = 0; before <= 100; before += 5) {
      for (let after = 0; after <= before; after += 5) {
        expect(consequence(move(before, after), true)).not.toMatch(/\d|%/)
      }
    }
  })

  it('says how hard it was to see', () => {
    expect(clarityNote(move(60, 30, { clarity: 'obvious' }))).toContain('quick look')
    expect(clarityNote(move(60, 30, { clarity: 'subtle' }))).toContain('hard to see')
    expect(clarityNote(move(60, 30))).toBe('')
  })

  it('names the tactic and tells missed from allowed', () => {
    const say = (which: 'missed' | 'allowed', tactic: Tactic) =>
      tacticNote(move(60, 30, { tactics: { missed: null, allowed: null, [which]: tactic } }), which)
    const san = 'Nd5'
    expect(say('missed', { kind: 'fork', san, later: 0, pieces: ['queen', 'rook'] })).toBe(
      'In the game you missed a fork: Nd5 attacks the queen and the rook.',
    )
    expect(say('allowed', { kind: 'fork', san, later: 1, pieces: ['rook', 'rook'] })).toBe(
      'You allowed a fork one move later: Nd5 attacks both rooks.',
    )
    expect(
      say('allowed', { kind: 'hanging', how: 'loose', by: 'knight', san, later: 0, pieces: ['rook'] }),
    ).toBe('You allowed a free rook: Nd5 takes it, and nothing protects it.')
    expect(say('missed', { kind: 'back-rank', san: 'Rd8#', later: 0, pieces: [], moves: 1 })).toBe(
      'In the game you missed a back rank mate in 1: Rd8# ends the game.',
    )
    expect(tacticNote(move(60, 30), 'missed')).toBe('')
  })

  it('describes good moves', () => {
    expect(praise(move(50, 50, { best_move: 'a2a3' }))).toBe('The best move here.')
    expect(praise(move(50, 49))).toBe('A good move.')
    expect(praise(move(50, 46))).toContain('a little better')
  })
})
