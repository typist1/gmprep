import { expect, it } from 'vitest'
import { myPlies } from '../../lib/choices'
import { describeLine } from '../../lib/tree'
import { START } from '../../lib/walk'
import { changesTo, importNote } from './changes'

const steps = describeLine(START, ['e2e4', 'e7e5', 'g1f3', 'b8c6'])

it('says what saving a line changes', () => {
  const mine = myPlies(steps, 'white')
  expect(changesTo(mine, {}).changes).toHaveLength(2)
  const { changes, replaced } = changesTo(mine, { [mine[0].position]: 'd2d4' })
  expect(changes).toHaveLength(2)
  expect(replaced).toMatchObject([{ san: 'e4', old: 'd4' }])
  const saved = { [mine[0].position]: 'e2e4', [mine[1].position]: 'g1f3' }
  expect(changesTo(mine, saved).changes).toEqual([])
})

it('says what an import did', () => {
  const nothing = { before: [], different: 0, left_out: 0, others: 0, unreadable: 0 }
  expect(importNote(nothing)).toBe('Nothing new to add.')
  const before = [{ position: 'x', move: null }]
  expect(importNote({ ...nothing, before, different: 1, left_out: 3 })).toBe(
    'Added 1 move. You kept your own move in 1 position. 3 moves after a different choice were left out.',
  )
})
