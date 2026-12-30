import { describe, expect, it } from 'vitest'
import type { Checked, Result } from './api'
import { readCandidates, readLine } from './notation'
import { verdict } from './words'

const FEN = '2k4r/ppp2b1p/2n1Np2/5P2/8/P3N3/1P3KPP/3R4 w - - 1 24'

describe('reading typed moves', () => {
  it('reads a line with numbers and marks', () => {
    const moves = ['e6c5', 'c6e5', 'f2g3']
    for (const text of ['Nc5 Ne5 Kg3', '24. Nc5! Ne5 25.Kg3', '24.Nc5, Ne5 25. Kg3?!']) {
      expect(readLine(FEN, text)).toEqual({ moves, error: '' })
    }
    const black = 'r3k2r/8/8/8/8/8/8/4K3 b kq - 0 1'
    expect(readLine(black, '1...0-0-0').moves).toEqual(['e8c8'])
    expect(readLine(black, '1… 0-0').moves).toEqual(['e8g8'])
  })
  it('says which move can’t be played', () => {
    expect(readLine(FEN, 'Nc5 Qh4')).toEqual({ moves: ['e6c5'], error: "Qh4 can't be played after Nc5." })
    expect(readLine(FEN, 'Qh4').error).toBe("Qh4 can't be played.")
    expect(readCandidates(FEN, 'Nc5, Qh4').error).toBe("Qh4 can't be played here.")
  })
  it('reads candidates from the same position, each one once', () => {
    expect(readCandidates(FEN, 'Nc5, h3 b4 Nc5').moves).toEqual(['e6c5', 'h2h3', 'b2b4'])
    expect(readLine(FEN, '  ')).toEqual({ moves: [], error: '' })
  })
})

const top = (move: string) => ({ move, cp: 0, mate: null, win: 60, line: [move] })
const good: Result = {
  found: true, held: true, broke: null, end: { cp: 0, mate: null, win: 60 }, ends: 'better',
  agrees: true, unfinished: null, missed: [],
}
const checked = (changes: Partial<Result> | null): Checked => ({
  result: changes && { ...good, ...changes },
  answer: { game_id: 1, ply: 47, san: 'Ng4', uci: 'e3g4', label: 'blunder', win_lost: 15, top_moves: [top('e6c5')] },
})
const LINE = ['e6c5', 'c6e5', 'f2g3']
const say = (changes: Partial<Result> | null, line = LINE) => {
  const { title, notes } = verdict(FEN, line, checked(changes))
  return [title, ...notes].join(' | ')
}

describe('what it says about a line', () => {
  it('that holds', () => {
    expect(say({})).toBe('Your line holds up | You judged the end of it right.')
    expect(say({ agrees: false })).toContain("at the end of it you're a bit better")
    expect(say({ unfinished: ['b7b6'] })).toContain('You stopped a move early: b6')
  })
  it('that breaks later', () => {
    const broke = { index: 1, mine: false, better: ['b7b6'], reply: [] }
    expect(say({ held: false, ends: null, broke })).toBe(
      'Nc5 is right, but the line breaks | You expected Ne5 after Nc5, but b6 is much stronger.',
    )
    expect(say({ held: false, ends: null, broke: { ...broke, index: 2, mine: true, better: ['b2b4'] } })).toContain(
      'After Ne5, your Kg3 lets it slip. b4 was the move.',
    )
  })
  it('that starts wrong', () => {
    const wrong = {
      found: false, held: false, ends: null, broke: { index: 0, mine: true, better: ['e6c5'], reply: [] },
    }
    expect(say({ ...wrong, missed: [top('e6c5')] }, ['e3g4'])).toBe(
      "Ng4 isn't the move | You didn't write down Nc5 at all.",
    )
    expect(say(wrong, ['e3g4'])).toContain('You had Nc5 on your list and chose against it.')
    expect(say(null, [])).toBe('Nc5 was the move')
  })
})
