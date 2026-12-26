import type { Judgement, Label, ReviewMove, Tactic } from '../api'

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

/** "the king and the rook", "both rooks". */
function named(pieces: string[]): string {
  if (pieces.length === 2 && pieces[0] === pieces[1]) return `both ${pieces[0]}s`
  const all = pieces.map((piece) => `the ${piece}`)
  return all.length < 2 ? all.join('') : `${all.slice(0, -1).join(', ')} and ${all.at(-1)}`
}

export const LATER = ['', ' one move later', ' two moves later']

/** Names the tactic and says how it works. Give it the move's `missed` or `allowed` one. */
export function tacticNote(move: ReviewMove, which: 'missed' | 'allowed'): string {
  const tactic = move.tactics[which]
  if (!tactic) return ''
  const [name, how] = explain(tactic)
  const start = which === 'missed' ? 'In the game you missed' : 'You allowed'
  return `${start} ${name}${LATER[tactic.later]}: ${tactic.san} ${how}.`
}

/** What a tactic is called and how it works: "a fork", "attacks the king and the rook". */
export function explain(tactic: Tactic): [name: string, how: string] {
  const { pieces } = tactic
  const [first, second] = pieces
  switch (tactic.kind) {
    case 'hanging':
      if (tactic.how === 'loose') return [`a free ${first}`, 'takes it, and nothing protects it']
      if (tactic.how === 'cheap') return [`a way to win a ${first}`, `takes it with a ${tactic.by}`]
      return [`a way to win a ${first}`, "takes it, and it isn't protected enough"]
    case 'fork':
      return ['a fork', `attacks ${named(pieces)}`]
    case 'pin':
      if (tactic.how === 'new') return ['a pin', `pins the ${first} to the ${second}`]
      if (tactic.how === 'attack') {
        return ['a pin', `attacks the ${first}, which is pinned to the ${second}`]
      }
      return ['a pin', `takes the ${first}, and the ${second} protecting it is pinned`]
    case 'skewer':
      return ['a skewer', `attacks the ${first}, with the ${second} behind it`]
    case 'discovered':
      return second === 'king'
        ? ['a discovered check', `opens a check from the ${first}`]
        : ['a discovered attack', `opens the ${first}'s attack on the ${second}`]
    case 'defender':
      return ['a removed defender', `takes the ${first}, the only piece protecting the ${second}`]
    case 'deflection':
      return ['a deflection', `pulls the ${first} away from protecting the ${second}`]
    case 'trapped':
      return [`a trapped ${first}`, 'attacks it, and it has nowhere safe to go']
    case 'promotion':
      return ['a promotion', 'gets the pawn through']
    case 'mate':
    case 'back-rank': {
      const name = tactic.kind === 'mate' ? 'mate' : 'a back rank mate'
      return [`${name} in ${tactic.moves}`, tactic.moves === 1 ? 'ends the game' : 'starts it']
    }
  }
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
