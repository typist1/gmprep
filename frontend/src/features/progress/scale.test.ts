import { expect, test } from 'vitest'
import { dayName, dayNumber, daysText, per100, ticks } from './scale'

test('ticks reach past both ends', () => {
  expect(ticks(1982, 2226)).toEqual([1900, 2000, 2100, 2200, 2300])
  expect(ticks(0, 34)).toEqual([0, 10, 20, 30, 40])
  expect(ticks(0, 11.4)).toEqual([0, 5, 10, 15])
  expect(ticks(2100, 2100)).toEqual([2100, 2101])
})

test('days are calendar days, whatever the timezone', () => {
  expect(dayName('2026-12-01', new Date(2026, 11, 24))).toBe('Dec 1')
  expect(dayName('2025-12-01', new Date(2026, 11, 24))).toContain('2025')
  expect(daysText({ from: '2026-12-01', to: '2026-12-01' })).not.toContain('to')
  expect(dayNumber('2026-03-30') - dayNumber('2026-03-01')).toBe(29)
})

test('rates', () => {
  expect([per100(0.0912), per100(0.26), per100(0)]).toEqual(['9.1', '26', '0'])
})
