import type { Exercise } from './api'
import type { Turn } from './turns'

const KEY = 'playout'

/** A game in progress, so a reload or a wrong tap on "back" doesn't lose it. */
export interface Unfinished {
  moves: string[]
  turns: Turn[]
  practice: boolean
}

export function keep(exercise: Exercise, game: Unfinished): void {
  const { game_id, ply } = exercise
  sessionStorage.setItem(KEY, JSON.stringify({ game_id, ply, ...game }))
}

export const forget = (): void => sessionStorage.removeItem(KEY)

export function unfinished(exercise: Exercise): Unfinished | null {
  const saved = JSON.parse(sessionStorage.getItem(KEY) ?? 'null')
  if (saved?.game_id !== exercise.game_id || saved.ply !== exercise.ply) return null
  return saved
}
