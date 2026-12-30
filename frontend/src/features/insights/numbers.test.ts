import { expect, test } from 'vitest'
import { toDateInput } from '../../lib/format'
import { clockTicks, count, daysBefore, rateText } from './numbers'

test('rates', () => {
  expect(rateText({ bad: 115, moves: 670 })).toBe('17%')
  expect(rateText({ bad: 26, moves: 1042 })).toBe('2.5%')
  expect(rateText({ bad: 0, moves: 0 })).toBe('–')
})

test('counts', () => {
  expect(count(1, 'game')).toBe('1 game')
  expect(count(1320, 'move')).toBe('1,320 moves')
})

test('days before, across months', () => {
  expect(toDateInput(daysBefore(new Date(2026, 0, 10), 30))).toBe('2025-12-11')
})

test('clock ticks', () => {
  expect(clockTicks(175)).toEqual([0, 60, 120])
  expect(clockTicks(58)).toEqual([0, 15, 30, 45])
  expect(clockTicks(600)).toEqual([0, 300, 600])
})
