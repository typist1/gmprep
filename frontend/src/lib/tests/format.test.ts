import { describe, expect, it } from 'vitest'
import { daysAway, shortDate } from '../format'

describe('daysAway', () => {
  it('counts calendar days', () => {
    const late = new Date(2026, 11, 30, 23, 59)
    expect(daysAway('2026-12-31', late)).toBe('tomorrow')
    expect(daysAway('2027-01-02', late)).toBe('in 3 days')
    expect(daysAway('2026-12-30', late)).toBe('today')
  })
})

describe('shortDate', () => {
  const now = new Date(2026, 11, 23, 12)
  const show = (...date: [number, number, number]) => shortDate(new Date(...date).toISOString(), now)

  it('drops what is obvious', () => {
    expect(show(2026, 11, 23)).toBe('Today')
    expect(show(2026, 11, 22)).not.toContain('2026')
    expect(show(2026, 11, 22)).toContain('22')
    expect(show(2025, 11, 23)).toContain('2025')
    expect(shortDate(null, now)).toBe('Unknown')
  })
})
