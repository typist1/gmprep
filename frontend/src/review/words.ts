import type { Judgement, Label, ReviewMove } from '../api'

/** Describes moves the way a person would, without percentages. */

/** "a big blunder", "a slight inaccuracy" and so on. `lost` is in win % points. */
export function severity(label: Exclude<Label, 'good'>, lost: number): string {
  if (label === 'blunder') {
    if (lost >= 35) return 'a huge blunder'
    return lost >= 22 ? 'a big blunder' : 'a blunder'
  }
  if (label === 'mistake') return 'a mistake'
  return lost < 7.5 ? 'a slight inaccuracy' : 'an inaccuracy'
}

type Standing = 'losing' | 'a bit worse' | 'about even' | 'a bit better' | 'winning'

/** `win` is from the side of the player it's about. */
export function standing(win: number): Standing {
  if (win <= 25) return 'losing'
  if (win <= 42) return 'a bit worse'
  if (win < 58) return 'about even'
  return win < 75 ? 'a bit better' : 'winning'
}

type Change = Pick<
  ReviewMove,
  'color' | 'mate_before' | 'mate_after' | 'win_before' | 'win_after'
>

/** What a bad move did to the game, from the side of whoever played it. */
export function consequence(move: Change, mine: boolean): string {
  const who = mine ? 'You' : 'They'
  const side = move.color === 'white' ? 1 : -1
  const mateFor = (mate: number | null) => (mate === null ? 0 : Math.sign(mate) * side)
  const [had, has] = [mateFor(move.mate_before), mateFor(move.mate_after)]
  if (has < 0 && had >= 0) return `It walks into a forced mate.`
  if (had > 0 && has <= 0) return `${who} had a forced mate and let it go.`

  const before = standing(move.win_before ?? 50)
  const after = standing(move.win_after ?? 50)
  if (before !== after) return `${who} went from ${before} to ${after}.`
  const are = mine ? "You're" : "They're"
  const were = `${who} were already`
  switch (after) {
    case 'winning':
      return `${are} still winning, but it just got harder.`
    case 'a bit better':
      return `${are} still better, but some of the edge is gone.`
    case 'about even':
      return "It's still about even, but there was more to be had."
    case 'a bit worse':
      return `${were} worse, and this doesn't help.`
    case 'losing':
      return `${were} losing, and this makes it harder to fight back.`
  }
}

/** How hard the mistake was to see. Empty when it was neither easy nor hard. */
export function clarityNote(move: ReviewMove): string {
  if (move.clarity === 'obvious') return 'A quick look a move or two ahead is enough to see it.'
  if (move.clarity === 'subtle') return 'This one is hard to see. It only shows up several moves deep.'
  return ''
}

/** For a move that wasn't bad. */
export function praise(move: ReviewMove): string {
  if (move.mate_after === 0) return 'Checkmate.'
  if (move.best_move === move.uci) return 'The best move here.'
  return (move.win_lost ?? 0) < 2 ? 'A good move.' : 'Fine, but there was something a little better.'
}

/** What to say about a tried move that isn't good enough. `instead` = of a game's mistake. */
export function whyNot(judgement: Judgement, instead = true): string {
  if (judgement.is_original) return "That's what you played in the game."
  if (judgement.label === 'inaccuracy') return "Close, but there's something better."
  if (judgement.label === 'mistake') return 'That gives away too much.'
  return instead ? "That's a blunder too." : "That's a blunder."
}
