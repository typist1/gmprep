import { describe, expect, it } from 'vitest'
import { NO_NOTE, noteAfter, progressText } from './notes'

const done = { type: 'done', saved: 0, checked: 1, behind: false, problems: [] as string[] } as const

describe('notes about automatic imports', () => {
  it('says nothing while no game was found', () => {
    expect(progressText(0)).toBe('')
    expect(noteAfter(NO_NOTE, done)).toEqual(NO_NOTE)
  })

  it('says how many came in and whether more follow', () => {
    expect(noteAfter(NO_NOTE, { ...done, saved: 1 }).found).toBe('1 new game came in.')
    expect(noteAfter(NO_NOTE, { ...done, saved: 50, behind: true }).found).toBe(
      '50 new games came in. There are more. They follow once these are analyzed.',
    )
  })

  it('keeps the last news, and drops a problem only when a check works again', () => {
    const old = { found: '3 new games came in.', problem: 'Offline.' }
    expect(noteAfter(old, { ...done, checked: 0 })).toBe(old)
    expect(noteAfter(old, done)).toEqual({ found: old.found, problem: '' })
  })
})
