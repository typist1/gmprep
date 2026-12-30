import { request } from '../../api'
import type { Color } from '../../api'

/** The user's move in each position, by the first four FEN fields. Both colors. */
export type SavedMoves = { [position: string]: string | undefined }

/** Null takes the move out. */
export interface Choice {
  position: string
  move: string | null
}

/** What was saved before a change. Saving these again undoes it. */
export interface Change {
  before: Choice[]
}

export interface PgnChange extends Change {
  /** Positions that kept the user's own move. */
  different: number
  /** Moves that could only follow a different one than the user's. */
  left_out: number
  /** More moves for the user in a position that already got one. */
  others: number
  unreadable: number
}

/** Game id, the ply of the move played there, and that move. */
export type Visit = [id: number, ply: number, san: string]

/** A reply met in games that has no answer. */
export interface Gap {
  /** UCI, up to and including the reply. */
  line: string[]
  name: string | null
  /** No other reply has an answer here either. */
  ends: boolean
  games: number
  visits: Visit[]
}

/** A position where the user played something else than the saved move. */
export interface Slip {
  /** UCI, up to the position. */
  line: string[]
  san: string
  name: string | null
  played: { san: string; games: number }[]
  games: number
  visits: Visit[]
}

export interface SuggestedLine {
  line: string[]
  /** How many of its moves aren't saved yet. */
  new: number
  /** Games that went this way to the end. */
  games: number
}

export interface Suggestion {
  name: string
  new: number
  lines: SuggestedLine[]
}

export interface Overview {
  moves: number
  lines: number
  openings: { name: string; line: string[]; moves: number }[]
  /** Saved moves that no line leads to anymore. */
  aside: string[]
  /** The opponent's moves with an answer, for each of their positions in the lines. */
  replies: { [position: string]: { uci: string; san: string; answer: string }[] | undefined }
  /** How games left the lines. Null without any lines. */
  games: { total: number; me?: number; opponent?: number; end?: number; stayed?: number } | null
  gaps: Gap[]
  slips: Slip[]
  suggestions: Suggestion[]
}

export async function getOverview(path: string): Promise<Overview> {
  return (await request(path)).json()
}

export async function getSavedMoves(): Promise<SavedMoves> {
  return (await request('/api/repertoire/moves')).json()
}

export async function saveMoves(moves: Choice[]): Promise<Change> {
  return (await request('/api/repertoire/moves', { moves })).json()
}

/** Takes out the move here and the ones only it led to. */
export async function removeMove(position: string): Promise<Change> {
  return (await request('/api/repertoire/remove', { position })).json()
}

export async function importLines(color: Color, pgn: string): Promise<PgnChange> {
  return (await request('/api/repertoire/pgn', { color, pgn })).json()
}

/** Where a game left the lines. Null if it didn't. */
export interface GameLeft {
  moves: number
  left: { by: 'me' | 'opponent' | 'end'; ply: number; san: string } | null
}

export async function getGameLeft(id: number): Promise<GameLeft> {
  return (await request(`/api/repertoire/games/${id}`)).json()
}
