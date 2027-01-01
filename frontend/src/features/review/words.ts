import type { ReviewGame } from './api'

/** What the worker is doing with this game, or null once it's done. */
export function analysisText({ status, analyzing, working }: Pick<ReviewGame, 'status' | 'analyzing' | 'working'>): string | null {
  if (status !== 'pending' && status !== 'first') return null
  if (!analyzing && !working) return 'Waiting for the worker. Is it running?'
  if (status === 'first') {
    return analyzing ? 'Looking deeper at your mistakes' : 'A deeper look at your mistakes comes next'
  }
  return analyzing ? 'Analyzing this game' : 'This game is analyzed next'
}
