import { describe, expect, it } from 'vitest'
import type { Exercise } from './api'
import { story, turnAt, whatItDid, worstTurn } from './turns'
import type { Turn } from './turns'

/** `wins` are from White's side. */
const turns = (...wins: number[]): Turn[] =>
  wins.map((win) => ({ eval: { cp: 0, mate: null, win }, label: null, best: null }))

describe('playing it out', () => {
  it('finds the move that gave away the most', () => {
    expect(worstTurn(turns(90, 88, 60, 30), 'white')).toBe(3)
    expect(worstTurn(turns(90, 40, 30), 'white')).toBe(1)
    expect(worstTurn(turns(10, 12, 60, 65), 'black')).toBe(2)
    expect(worstTurn(turns(10, 90), 'white')).toBeNull()
  })

  it('blames no single move when it slipped little by little', () => {
    expect(worstTurn(turns(90, 82, 74, 66, 58, 50), 'white')).toBeNull()
    expect(worstTurn(turns(90), 'white')).toBeNull()
  })

  it('says what the move did from the side of the user', () => {
    expect(whatItDid(turns(10, 50), 1, 'black')).toBe('You went from winning to about even.')
    expect(whatItDid(turns(90, 50), 1, 'white')).toBe('You went from winning to about even.')
  })

  it('uses the eval after each of my moves for the reply too', () => {
    expect([0, 1, 2, 3, 4].map(turnAt)).toEqual([0, 1, 1, 2, 2])
  })

  it('says when only the clock was the problem', () => {
    const game = { outcome: 'lost', ended: 'timeout', still_winning: true } as Exercise
    expect(story(game)).toContain('The position was fine.')
    expect(story({ ...game, still_winning: false })).toContain('slipped')
    expect(story({ ...game, ended: 'resigned' })).toContain('lost')
  })
})
