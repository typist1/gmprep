import type { ReviewMove } from '../../api'
import { tacticNote } from '../../lib/words'
import type { Position, Result, SoFar } from './api'

/** A move the user answered. `reply` is empty when they said it was safe. */
export interface Answered {
  position: Position
  result: Result
  reply: string
}

export const isRight = ({ result, reply }: Answered): boolean =>
  result.unsafe ? result.found : !reply

/** The answer in one line and then why. */
export function verdict(answered: Answered): { title: string; why: string } {
  const { position: { san }, result, reply } = answered
  const { unsafe, found, judgement } = result
  if (!unsafe) {
    const why = 'Nothing your opponent can play makes it a bad move.'
    if (!reply) return { title: `Right, ${san} is safe`, why }
    return { title: `${san} is safe`, why: `${reply} doesn't hurt you.` }
  }
  if (!result.tactic) {
    return {
      title: `Right, ${san} isn't safe`,
      why: `The first check of this game missed that. ${reply} makes it a bad move.`,
    }
  }
  const tactic = tacticNote({ tactics: { missed: null, allowed: result.tactic } } as ReviewMove, 'allowed')
  if (found) {
    const other = judgement?.correct ? '' : `${reply} hurts, but there's something even stronger. `
    return { title: `Right, ${san} isn't safe`, why: other + tactic }
  }
  return {
    title: reply ? `It isn't safe, but not because of ${reply}` : `${san} isn't safe`,
    why: tactic,
  }
}

/** The same in a few words, for the list after a round. */
export function shortVerdict({ result, reply }: Answered): string {
  if (!result.unsafe) return reply ? `safe, you feared ${reply}` : 'safe, and you saw it'
  if (result.found) return `not safe, and you found ${reply}`
  return reply ? `not safe, but not because of ${reply}` : 'not safe, you said it was'
}

export function count(answered: Answered[]): SoFar {
  const unsafe = answered.filter(({ result }) => result.unsafe)
  const safe = answered.filter(({ result }) => !result.unsafe)
  return {
    unsafe: unsafe.length,
    found: unsafe.filter(({ result }) => result.found).length,
    felt: unsafe.filter(({ result, reply }) => reply && !result.found).length,
    safe: safe.length,
    trusted: safe.filter(({ reply }) => !reply).length,
  }
}
