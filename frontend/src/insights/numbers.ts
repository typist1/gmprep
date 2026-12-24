import type { Bar } from './api'

/** "17%", with a decimal when it's small enough to matter. */
export function rateText(bar: Pick<Bar, 'bad' | 'moves'>): string {
  if (bar.moves === 0) return '–'
  const rate = (100 * bar.bad) / bar.moves
  return `${rate < 10 ? +rate.toFixed(1) : Math.round(rate)}%`
}

export function count(amount: number, one: string, many = `${one}s`): string {
  return `${amount.toLocaleString('en')} ${amount === 1 ? one : many}`
}

/** Midnight that many calendar days earlier, in the user's timezone. */
export function daysBefore(today: Date, days: number): Date {
  return new Date(today.getFullYear(), today.getMonth(), today.getDate() - days)
}

/** Round clock values for an axis that reaches `most` seconds: 0, 60, 120 and so on. */
export function clockTicks(most: number): number[] {
  const step = [5, 10, 15, 30, 60, 120, 300, 600, 900, 1800].find((size) => most / size <= 4) ?? 3600
  return Array.from({ length: Math.floor(most / step) + 1 }, (_, index) => index * step)
}
