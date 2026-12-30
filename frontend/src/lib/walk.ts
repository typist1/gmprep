import { Chess } from 'chess.js'
import type { Color, TimeClass } from '../api'
import { toDateInput } from './format'
import { describeLine } from './tree'
import type { Openings, Position } from '../features/openings/api'

export const START = new Chess().fen()
/** The server covers this much of each game: 15 moves by both sides. */
export const MAX_PLY = 30

const TYPES: string[] = ['bullet', 'blitz', 'rapid', 'classical', 'daily'] satisfies TimeClass[]

/** What the address says, as in #/openings/black/e2e4-c7c5?type=blitz&days=30 */
export interface Place {
  color: Color
  /** UCI, from the start of the game. */
  moves: string[]
  type: TimeClass | null
  days: number | null
}

/** `cut` means the address had a move that can't be played. The line stops before it. */
export function placeFrom(hash: string): Place & { cut: boolean } {
  const [path, search] = hash.split('?')
  const parts = path.split('/')
  const side = parts.findIndex((part) => part === 'white' || part === 'black')
  const [color, line] = side < 0 ? [] : parts.slice(side)
  const query = new URLSearchParams(search)
  const asked = line ? line.split('-') : []
  const moves = describeLine(START, asked).map((move) => move.uci)
  const type = query.get('type') ?? ''
  const days = Number(query.get('days'))
  return {
    color: color === 'black' ? 'black' : 'white',
    moves,
    type: TYPES.includes(type) ? (type as TimeClass) : null,
    days: Number.isInteger(days) && days > 0 && days < 10_000 ? days : null,
    cut: moves.length < asked.length,
  }
}

/** The pages that walk through moves. They share one kind of address. */
export type WalkPageName = 'openings' | 'repertoire' | `opponents/${number}`

export function addressOf(
  { color, moves, type, days }: Place,
  page: WalkPageName = 'openings',
): string {
  const query = new URLSearchParams()
  if (type) query.set('type', type)
  if (days) query.set('days', String(days))
  const search = query.toString()
  const line = moves.length ? `/${moves.join('-')}` : ''
  return `#/${page}/${color}${line}${search && `?${search}`}`
}

/** The day this many days ago, in the user's timezone. */
export function sinceDay(days: number | null, now = new Date()): string | null {
  if (!days) return null
  return toDateInput(new Date(now.getFullYear(), now.getMonth(), now.getDate() - days))
}

/** What makes two positions the same: the first four FEN fields, without move counters. */
export const positionOf = (fen: string): string => fen.split(' ').slice(0, 4).join(' ')

/** "4. " before White's move and "4... " before Black's. The first move is ply 1. */
export const moveNumber = (ply: number): string =>
  `${Math.ceil(ply / 2)}${ply % 2 ? '. ' : '... '}`

/** Where a line leaves the user's games: the last position that several of them
 * reached, and the move that was played from there on this line. */
export function leftAt(data: Openings, fens: string[], moves: string[]) {
  for (let at = moves.length - 1; at >= 0; at--) {
    const from: Position | undefined = data.positions[positionOf(fens[at])]
    if (from) return { at, move: from.moves.find(({ uci }) => uci === moves[at]) ?? null }
  }
  return { at: 0, move: null }
}

/** "about 1 pawn", "about 0.6 pawns" */
export function pawns(cost: number): string {
  const text = cost >= 9.5 ? '10 or more' : cost.toFixed(1).replace(/\.0$/, '')
  return `about ${text} ${text === '1' ? 'pawn' : 'pawns'}`
}
