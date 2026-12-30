import { describe, expect, it } from 'vitest'
import type { PuzzleStep, ReviewStep } from './api'
import { inSession } from '../../lib/session'
import { STEPS } from './steps'

const step = (about: Partial<PuzzleStep['about']>, done = 0, total = 8): PuzzleStep => ({
  key: 'puzzles',
  done,
  total,
  about: { next_due: null, tomorrow: 0, due_tomorrow: 0, ...about },
})

const review = (game: ReviewStep['about']['game']): ReviewStep => ({
  key: 'review',
  done: 0,
  total: 1,
  about: { game },
})

describe('steps of the session', () => {
  it('says what comes back', () => {
    const later = (about: Partial<PuzzleStep['about']>) => STEPS.puzzles.later!(step(about))
    expect(later({ tomorrow: 8, due_tomorrow: 3 })).toBe(
      'Tomorrow there are 8 puzzles, 3 of them from before.',
    )
    expect(later({ tomorrow: 8 })).toBe('Tomorrow there are 8 new puzzles.')
    expect(later({ tomorrow: 1, due_tomorrow: 1 })).toBe('Tomorrow 1 puzzle comes back.')
    expect(later({ tomorrow: 5, due_tomorrow: 5 })).toBe('Tomorrow 5 puzzles come back.')
    expect(later({ next_due: '2020-01-01' })).toBe('The next puzzle comes back today.')
    expect(later({})).toBe('')
  })

  it('names the opponent, even an unknown one', () => {
    const game = { id: 7, white: 'me', black: null, date_played: null, color: 'white' as const }
    expect(STEPS.review.note(review(game))).toBe('Against an unknown player, no date')
    expect(STEPS.review.note(review({ ...game, color: 'black' }))).toBe('Against me, no date')
  })

  it('opens pages that know they are part of the session', () => {
    expect(inSession(STEPS.puzzles.to(step({})))).toBe(true)
    expect(inSession('#/puzzles/12?session=1')).toBe(true)
    expect(inSession('#/puzzles/12?practice=ahead')).toBe(false)
  })
})
