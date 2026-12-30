import { describe, expect, it } from 'vitest'
import type { ReviewMove } from '../../api'
import type { ReviewGame } from '../review/api'
import { badAfter, clockStory, turnedOut } from './story'
import type { ClockStory } from './story'

/** One of White's moves: seconds spent, the clock after it, and what else matters. */
type Mine = [spent: number, clock: number, more?: Partial<ReviewMove>]

function game(mine: Mine[], more: Partial<ReviewGame> = {}): ReviewGame {
  const moves = mine.flatMap(([time_spent, clock_seconds, extra], index) => [
    {
      ply: 2 * index + 1, color: 'white', san: 'Nf3', uci: 'g1f3', best_move: 'e2e4',
      time_spent, clock_seconds, label: 'good', win_before: 50, win_after: 50, win_lost: 0, ...extra,
    },
    {
      ply: 2 * index + 2, color: 'black', san: 'Nf6', uci: 'g8f6', time_spent: 60,
      clock_seconds: 150 - index, label: 'blunder', win_before: 50, win_after: 50, win_lost: 0,
    },
  ])
  return {
    color: 'white', result: 'black', ended: 'resigned', time_class: 'blitz', base_time: 180,
    increment: 2, moves, ...more,
  } as unknown as ReviewGame
}

const story = (...args: Parameters<typeof game>) => clockStory(game(...args)) as ClockStory
const blunder = { label: 'blunder', win_lost: 30 } as const

describe('where the time went', () => {
  it("lists my longest thinks, not the opponent's", () => {
    const { thinks } = story([[19, 163], [25, 140], [40, 102], [21, 83], [22, 63]])
    expect(thinks.map((move) => move.time_spent)).toEqual([40, 25, 22])
  })

  it('goes by the time control', () => {
    expect(story([[25, 280], [40, 242]], { base_time: 300 }).thinks).toHaveLength(1)
    expect(story([[7, 53]], { base_time: 60, time_class: 'bullet' }).thinks).toHaveLength(1)
  })

  it('says when the clock got low and what came after', () => {
    const { low } = story([[60, 122, blunder], [63, 59], [5, 56, blunder], [3, 55, blunder]])
    expect(low).toMatchObject({ limit: 'a minute', theirs: 150, bad: 3, after: 2 })
    expect(low!.move.ply).toBe(3)
    expect(badAfter(low!)).toBe('2 of your 3 bad moves came after that.')
    expect(badAfter({ bad: 2, after: 0 })).toBe('')
    expect(badAfter({ bad: 2, after: 2 })).toBe('Both of your bad moves came after that.')
  })

  it('finds a bad move played at once, only with time left and the game open', () => {
    const quick = (left: number, more: object) =>
      story([[20, left], [1, left, { ...blunder, ...more }]]).instant
    expect(quick(120, {})).toMatchObject({ left: 120, move: { ply: 3 } })
    expect(quick(50, {})).toBeNull()
    expect(quick(120, { time_spent: 4 })).toBeNull()
    expect(quick(120, { win_before: 95 })).toBeNull()
  })

  it('says how I stood when the time ran out', () => {
    const lost = game([[20, 5]], { ended: 'timeout' })
    lost.moves[1].win_after = 10 // the opponent's side
    expect((clockStory(lost) as ClockStory).ended).toBe('You lost on time while you were winning.')
    lost.result = 'white'
    expect((clockStory(lost) as ClockStory).ended).toBe('You won on time while you were winning.')
    lost.moves[1].win_after = null
    expect((clockStory(lost) as ClockStory).ended).toBe('You won on time.')
  })

  it('stays quiet without clocks or a reason', () => {
    const none = game([[20, 5]])
    for (const move of none.moves) move.clock_seconds = null
    expect(clockStory(none)).toBe('no clocks')
    expect(clockStory({ ...none, time_class: 'daily' })).toBeNull()
    expect(clockStory(game([[2, 179], [3, 178]]))).toBeNull()
    expect(clockStory(game([[20, 160]], { time_class: null, base_time: null }))).toBeNull()
  })
})

describe('how a long think turned out', () => {
  const said = (more: Partial<ReviewMove>) => turnedOut(game([[30, 100, more]]).moves[0])

  it('uses what is known', () => {
    expect(said({ uci: 'e2e4' })).toBe('the best move')
    expect(said({ win_lost: 1 })).toBe('a good move')
    expect(said({ win_lost: 4 })).toBe('a decent move')
    expect(said(blunder)).toBe('a big blunder')
    expect(said({ win_before: 96, uci: 'e2e4' })).toBe('already winning')
    expect(said({ label: null, win_before: null })).toBe('')
  })
})
