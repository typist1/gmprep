import { expect, test } from 'vitest'
import type { Everyone, Fetching, Opponent } from './api'
import { busyWith, statusOf } from './waiting'

const opponent = (checked: number): Opponent => ({
  id: 3, site: 'lichess', username: 'rival', name: 'Rival', fetched_at: '', games: 10, checked,
})
const fetching = (error: string | null = null): Fetching => ({
  id: 7, site: 'lichess', username: 'rival', games: 4, part: 0.2, message: null, error,
})
const KEY = 'lichess/rival'
const step = (everyone: Everyone) => statusOf(KEY, everyone).step

test('goes from getting games to checking to ready', () => {
  expect(step({ opponents: [], fetching: [fetching()] })).toBe('fetching')
  expect(step({ opponents: [opponent(0)], fetching: [] })).toBe('checking')
  expect(step({ opponents: [opponent(10)], fetching: [] })).toBe('ready')
})

test('an update counts as on its way, even with the old games there', () => {
  expect(step({ opponents: [opponent(10)], fetching: [fetching()] })).toBe('fetching')
})

test('says so when it failed or the server was stopped halfway', () => {
  expect(statusOf(KEY, { opponents: [], fetching: [fetching('Nobody')] })).toMatchObject({
    step: 'failed', name: 'rival', message: 'Nobody', id: 7,
  })
  expect(statusOf(KEY, { opponents: [], fetching: [] })).toMatchObject({ step: 'failed', id: null })
})

test('a failed one is nothing to wait for', () => {
  expect(busyWith({ opponents: [opponent(10)], fetching: [fetching('Nobody')] })).toEqual([])
  expect(busyWith({ opponents: [opponent(9)], fetching: [fetching()] })).toEqual([KEY])
})
