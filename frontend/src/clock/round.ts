import { severity } from '../review/words'
import type { Position, Result } from './api'

/** A position the user decided. */
export interface Decided {
  position: Position
  result: Result
  /** What they played now. Empty when the time ran out. */
  san: string
  seconds: number
}

/** The numbers under a finished round. */
export function summary(decided: Decided[]) {
  const count = (matches: (one: Decided) => boolean) => decided.filter(matches).length
  const average = (value: (one: Decided) => number) =>
    Math.round(decided.reduce((sum, one) => sum + value(one), 0) / decided.length)
  return {
    good: count(({ result }) => !!result.judgement?.correct),
    goodInGame: count(({ result }) => result.answer.label === 'good'),
    ranOut: count(({ result }) => !result.judgement),
    seconds: average(({ seconds }) => seconds),
    secondsInGame: average(({ position }) => position.time_spent),
  }
}

/** How the choice went: "a good move", "a big blunder" or "out of time". */
export function verdictNow({ color }: Position, { judgement, answer }: Result): string {
  if (!judgement) return 'out of time'
  if (judgement.correct || !judgement.label || judgement.label === 'good') return 'a good move'
  const win = color === 'white' ? judgement.win : 100 - judgement.win
  return severity(judgement.label, answer.best.win - win)
}

/** How the move from the game went. */
export const verdictThen = ({ answer: { label, win_lost } }: Result): string =>
  label === 'good' ? 'a good move' : severity(label, win_lost)
