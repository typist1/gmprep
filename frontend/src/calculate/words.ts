import { describeLine } from '../review/tree'
import type { Checked, Verdict } from './api'

export const STANDING: Record<Verdict, string> = {
  winning: "I'm winning",
  better: "I'm better",
  even: "It's about even",
  worse: "I'm worse",
  losing: "I'm losing",
}

const IS: Record<Verdict, string> = {
  winning: "you're winning",
  better: "you're a bit better",
  even: "it's about even",
  worse: "you're a bit worse",
  losing: "you're losing",
}

const san = (fen: string, moves: string[]) => describeLine(fen, moves).at(-1)?.san ?? ''

const list = (names: string[]) =>
  names.length > 1 ? `${names.slice(0, -1).join(', ')} and ${names.at(-1)}` : names[0]

/** What to say about a checked line: a title, then one sentence for each thing to learn. */
export function verdict(fen: string, line: string[], { result, answer }: Checked) {
  const best = san(fen, [answer.top_moves[0].move])
  if (!result) return { title: `${best} was the move`, notes: [] }
  const notes: string[] = []
  const first = san(fen, line.slice(0, 1))
  const { broke, unfinished, ends } = result
  if (broke && broke.index > 0) {
    const before = line.slice(0, broke.index)
    const wrote = san(fen, [...before, line[broke.index]])
    const better = san(fen, [...before, broke.better[0]])
    const after = san(fen, before)
    notes.push(
      broke.mine
        ? `After ${after}, your ${wrote} lets it slip. ${better} was the move.`
        : `You expected ${wrote} after ${after}, but ${better} is much stronger.`,
    )
  }
  const missed = result.missed.map(({ move }) => san(fen, [move]))
  if (missed.length) {
    notes.push(
      result.found
        ? `${list(missed)} was just as good, and wasn't on your list.`
        : `You didn't write down ${list(missed)} at all.`,
    )
  } else if (!result.found) {
    notes.push(`You had ${best} on your list and chose against it.`)
  }
  if (ends) {
    notes.push(
      result.agrees
        ? 'You judged the end of it right.'
        : `But at the end of it ${IS[ends]}, so look at that position again.`,
    )
  }
  if (unfinished) {
    notes.push(`You stopped a move early: ${san(fen, [...line, unfinished[0]])} still had to be seen.`)
  }
  const title = result.held
    ? 'Your line holds up'
    : result.found ? `${first} is right, but the line breaks` : `${first} isn't the move`
  return { title, notes }
}
