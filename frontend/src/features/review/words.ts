import type { ReviewGame } from './api'

/** What the worker is doing with this game, or null once it's done. */
export function analysisText({ status, analyzing, working }: Pick<ReviewGame, 'status' | 'analyzing' | 'working'>): string | null {
  if (status === 'first') {
    return analyzing ? 'Looking deeper at your mistakes' : 'A deeper look at your mistakes comes later'
  }
  if (status !== 'pending') return null
  if (analyzing) return 'Analyzing this game'
  return working ? 'This game is analyzed next' : 'Waiting for the worker. Is it running?'
}
