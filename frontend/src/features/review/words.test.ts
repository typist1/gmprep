import { expect, it } from 'vitest'
import { analysisText } from './words'

const text = (status: 'pending' | 'first' | 'second' | 'failed', analyzing = false, working = analyzing) =>
  analysisText({ status, analyzing, working })

it('only says it is analyzing when the worker is on this game', () => {
  expect(text('pending', true)).toBe('Analyzing this game')
  expect(text('pending', false, true)).toBe('This game is analyzed next')
  expect(text('pending')).toMatch(/worker/)
  expect(text('first', true)).toBe('Looking deeper at your mistakes')
  expect(text('first', false, true)).toMatch(/comes next/)
  expect(text('first')).toMatch(/worker/)
})

it('says nothing once there is nothing to wait for', () => {
  expect([text('second'), text('failed')]).toEqual([null, null])
})
