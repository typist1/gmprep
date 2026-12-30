import type { Color, Phase, ReviewMove } from '../api'

/** cp, mate and win are all from White's side. */
export interface Eval {
  cp: number | null
  mate: number | null
  win: number
}

export function evalText({ cp, mate }: Pick<Eval, 'cp' | 'mate'>): string {
  if (mate === 0) return '#'
  if (mate !== null) return `${mate > 0 ? '' : '−'}M${Math.abs(mate)}`
  const pawns = Math.round((cp ?? 0) / 10) / 10
  const sign = pawns > 0 ? '+' : pawns < 0 ? '−' : ''
  return sign + Math.abs(pawns).toFixed(1)
}

/** Short enough for the eval bar: whole pawns from 10 up. */
export function barText(value: Pick<Eval, 'cp' | 'mate'>): string {
  const pawns = Math.round((value.cp ?? 0) / 100)
  if (value.mate !== null || Math.abs(value.cp ?? 0) < 995) return evalText(value)
  return `${pawns > 0 ? '+' : '−'}${Math.abs(pawns)}`
}

/** The saved eval of a game position, or null if it isn't analyzed yet. */
export function savedEval(moves: ReviewMove[], ply: number): Eval | null {
  const move = moves[Math.max(0, ply - 1)]
  if (!move) return null
  const before = ply === 0
  const cp = before ? move.cp_before : move.cp_after
  const mate = before ? move.mate_before : move.mate_after
  const win = before ? move.win_before : move.win_after
  if ((cp === null && mate === null) || win === null) return null
  return { cp, mate, win: move.color === 'white' ? win : 100 - win }
}

/** Plies where this side played an inaccuracy or worse. */
export function mistakePlies(moves: ReviewMove[], color: Color): number[] {
  return moves
    .filter((move) => move.color === color && move.label && move.label !== 'good')
    .map((move) => move.ply)
}

/** Whether the user got through the game: to its last move, or through all their
 * mistakes. `seen` has the mistakes whose answer they saw. */
export function finishedReview(
  moves: ReviewMove[],
  color: Color,
  ply: number,
  seen: ReadonlySet<number>,
): boolean {
  if (ply === moves.length) return true
  const mistakes = mistakePlies(moves, color)
  return mistakes.length > 0 && mistakes.every((mistake) => seen.has(mistake))
}

/** Where each phase of the game begins, as the ply of its first position. */
export function phaseStarts(moves: ReviewMove[]): { phase: Phase; ply: number }[] {
  const starts: { phase: Phase; ply: number }[] = []
  for (const { phase, ply } of moves) {
    if (phase && phase !== starts.at(-1)?.phase) starts.push({ phase, ply: ply - 1 })
  }
  return starts
}

/** The clock each side saw at this point: its own last move, or the starting time. */
export function clockAt(
  moves: ReviewMove[],
  ply: number,
  color: Color,
  baseTime: number | null,
): number | null {
  for (let index = ply - 1; index >= 0; index--) {
    if (moves[index].color === color) return moves[index].clock_seconds
  }
  return moves.some((move) => move.clock_seconds !== null) ? baseTime : null
}

export function clockText(seconds: number | null): string {
  if (seconds === null) return 'No clock data'
  const tenths = Math.floor(seconds * 10)
  const whole = Math.floor(tenths / 10)
  const pad = (value: number) => String(value).padStart(2, '0')
  const hours = Math.floor(whole / 3600)
  const minutes = Math.floor((whole % 3600) / 60)
  if (hours) return `${hours}:${pad(minutes)}:${pad(whole % 60)}`
  const base = `${minutes}:${pad(whole % 60)}`
  return seconds < 20 ? `${base}.${tenths % 10}` : base
}

export function spentText(seconds: number | null): string {
  if (seconds === null) return 'No clock data'
  if (seconds < 10) return `${seconds.toFixed(1)}s`
  if (seconds < 60) return `${Math.round(seconds)}s`
  const whole = Math.round(seconds)
  return `${Math.floor(whole / 60)}m ${whole % 60}s`
}
