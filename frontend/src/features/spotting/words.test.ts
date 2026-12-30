import { expect, it } from 'vitest'
import type { Judgement, Tactic } from '../../api'
import type { Position, Result } from './api'
import { count, isRight, shortVerdict, verdict } from './words'
import type { Answered } from './words'

const fork: Tactic = { kind: 'fork', san: 'Nf3+', later: 0, pieces: ['king', 'queen'] }

const one = (reply: string, result: Partial<Result>, best = true): Answered => ({
  position: { san: 'Rd1' } as Position,
  reply,
  result: {
    unsafe: false,
    found: false,
    tactic: null,
    judgement: reply ? ({ correct: best } as Judgement) : null,
    ...result,
  } as Result,
})

const unsafe = { unsafe: true, tactic: fork }
const caught = one('Nf3+', { ...unsafe, found: true })
const weaker = one('Nd3', { ...unsafe, found: true }, false)
const wrongReason = one('Qh4', unsafe, false)
const missed = one('', unsafe)
const trusted = one('', {})
const alarm = one('Qh4', {})
const saw = one('Qh4', { unsafe: true, found: true })

it('says what the answer was and why', () => {
  const tactic = 'You allowed a fork: Nf3+ attacks the king and the queen.'
  expect(verdict(caught)).toEqual({ title: "Right, Rd1 isn't safe", why: tactic })
  expect(verdict(weaker).why).toBe(`Nd3 hurts, but there's something even stronger. ${tactic}`)
  expect(verdict(wrongReason)).toEqual({ title: "It isn't safe, but not because of Qh4", why: tactic })
  expect(verdict(missed)).toEqual({ title: "Rd1 isn't safe", why: tactic })
  expect(verdict(trusted).title).toBe('Right, Rd1 is safe')
  expect(verdict(alarm)).toEqual({ title: 'Rd1 is safe', why: "Qh4 doesn't hurt you." })
  expect(verdict(saw).why).toMatch('missed that. Qh4 makes it a bad move.')
})

it('counts both kinds of errors apart', () => {
  const all = [caught, weaker, wrongReason, missed, trusted, alarm, saw]
  expect(all.map(isRight)).toEqual([true, true, false, false, true, false, true])
  expect(count(all)).toEqual({ unsafe: 5, found: 3, felt: 1, safe: 2, trusted: 1 })
  expect(shortVerdict(alarm)).toBe('safe, you feared Qh4')
})
