import { request } from '../../api'
import type { Color } from '../../api'
import { toDateInput } from '../../lib/format'
import type { NextPuzzle } from '../puzzles/api'

interface StepOf<Key extends string, About> {
  key: Key
  done: number
  /** 0 when there is nothing to do today. */
  total: number
  about: About
}

export type PuzzleStep = StepOf<
  'puzzles',
  {
    /** When the next one comes back after today, as YYYY-MM-DD. */
    next_due: string | null
    /** How many tomorrow's session has, and how many of those come back. */
    tomorrow: number
    due_tomorrow: number
  }
>

export type ReviewStep = StepOf<
  'review',
  {
    /** The game to review, or the one reviewed today. Missing without one. */
    game?: {
      id: number
      white: string | null
      black: string | null
      date_played: string | null
      color: Color
    }
  }
>

export type PlayoutStep = StepOf<'playout', object>

export type DrillsStep = StepOf<
  'drills',
  {
    /** How many of the ones left were never played right before. */
    fresh: number
  }
>

export type ClockStep = StepOf<'clock', object>

export type EndgamesStep = StepOf<'endgames', object>

/** One part of today's session. Each kind has its words in steps.ts. */
export type Step =
  | PuzzleStep
  | DrillsStep
  | PlayoutStep
  | ClockStep
  | EndgamesStep
  | ReviewStep

export interface Training {
  steps: Step[]
  /** Days practiced in a row. */
  streak: number
}

/** A puzzle of today's session, and how far the session is. */
export interface SessionPuzzle extends NextPuzzle {
  session: { done: number; total: number }
}

/** The user's own date, and the timezone that says which moments are in it. */
export function day(): URLSearchParams {
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone
  return new URLSearchParams({ today: toDateInput(new Date()), zone })
}

export async function getTraining(): Promise<Training> {
  return (await request(`/api/training?${day()}`)).json()
}

export async function getSessionPuzzle(): Promise<SessionPuzzle> {
  return (await request(`/api/training/puzzle?${day()}`)).json()
}
