import { request } from '../../api'
import type { Color, Label, TimeClass } from '../../api'

/** A hard position, without a word about how the game went on. */
export interface Position {
  id: number
  white: string | null
  black: string | null
  white_rating: number | null
  black_rating: number | null
  time_class: TimeClass
  date_played: string | null
  color: Color
  fen_before: string
  last_move: string
}

export interface Next {
  position: Position | null
  left: number
  tried: number
  found: number
  held: number
  /** Games the worker hasn't searched for hard positions yet. */
  unsearched: number
}

export const VERDICTS = ['winning', 'better', 'even', 'worse', 'losing'] as const
export type Verdict = (typeof VERDICTS)[number]

export interface TopMove {
  move: string
  cp: number | null
  mate: number | null
  /** From the user's side. */
  win: number
  line: string[]
}

export interface Result {
  /** Whether the first move was right. */
  found: boolean
  /** Whether the whole line was. */
  held: boolean
  /** The first move that breaks the line. */
  broke: {
    index: number
    /** Whether it was a move of the user's own side. */
    mine: boolean
    /** What was stronger there. */
    better: string[]
    /** What it runs into. */
    reply: string[]
  } | null
  /** The eval where the check stopped, from White's side. */
  end: { cp: number | null; mate: number | null; win: number }
  /** Null if the line broke. */
  ends: Verdict | null
  /** Whether the user judged the end right. */
  agrees: boolean
  /** The line stopped where one move still had to be found. */
  unfinished: string[] | null
  /** Right moves the user never wrote down. */
  missed: TopMove[]
}

export interface Checked {
  /** Null if the user only asked for the answer. */
  result: Result | null
  answer: {
    game_id: number
    ply: number
    san: string
    uci: string
    label: Label | null
    win_lost: number | null
    top_moves: TopMove[]
  }
}

export interface Written {
  candidates: string[]
  line: string[]
  verdict: Verdict | null
  seconds: number
}

export async function getNext(): Promise<Next> {
  return (await request('/api/calculate')).json()
}

export async function getPosition(id: number): Promise<Position> {
  return (await request(`/api/calculate/${id}`)).json()
}

/** Only the first answer to a position is saved. */
export async function checkLine(id: number, written: Written): Promise<Checked> {
  return (await request(`/api/calculate/${id}`, written)).json()
}
