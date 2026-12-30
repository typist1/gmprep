import { describe, expect, it } from 'vitest'
import type { OwnEndgame } from './api'
import { alsoRight, noteOf, titleOf, whatWentWrong, whyOver } from './words'

const mine: OwnEndgame = {
  key: '7-91', goal: 'win', color: 'black', fen: '', ply: 92, next_due: null, kept: null,
  game_id: 7, white: null, black: 'me', time_class: 'blitz', date_played: null, time_left: null,
  last_move: null,
}

describe('endgames in words', () => {
  it('names the opponent, even an unknown one', () => {
    expect(titleOf(mine)).toBe('Against an unknown player, no date')
    expect(titleOf({ ...mine, color: 'white' })).toBe('Against me, no date')
  })

  it('says how the last try went', () => {
    expect(noteOf(mine)).toBe('Win with Black')
    expect(noteOf({ ...mine, goal: 'draw', kept: false, next_due: '2020-01-01' })).toBe(
      'Hold the draw with Black. You gave it away last time, and it comes back today',
    )
  })

  it('says what a wrong move did, for the right side', () => {
    const wrong = (result: 'draw' | 'loss', goal: 'win' | 'draw', reply = 'Kg5') =>
      whatWentWrong({ ended: 'slipped', result }, goal, 'white', 'Kd5', reply)
    expect(wrong('draw', 'win')).toEqual({ title: 'Kd5 gives away the win', note: "It's a draw after Kg5." })
    expect(wrong('loss', 'draw')).toEqual({ title: 'Kd5 loses', note: 'Black wins after Kg5.' })
    expect(whatWentWrong({ ended: 'stalemate', result: 'draw' }, 'win', 'white', 'Qc7', '').note)
      .toContain('Stalemate')
  })

  it('names the other right moves', () => {
    expect(alsoRight([])).toBe('Nothing else does.')
    expect(alsoRight(['Kd5'])).toBe('So does Kd5.')
    expect(alsoRight(['Kd5', 'Kf5', 'e4'])).toBe('So do Kd5, Kf5 and e4.')
    expect(alsoRight(['a', 'b', 'c', 'd'])).toBe('So do 4 other moves.')
  })

  it('says why it ended', () => {
    expect(whyOver('held', 'draw')).toBe("It's still a draw after 15 moves. That's enough.")
    expect(whyOver('stalemate', 'draw')).toContain('Stalemate')
  })
})
