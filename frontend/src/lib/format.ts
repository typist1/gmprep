import type { Color, ImportCounts } from '../api'

export function summarize({ saved, already_had, skipped }: ImportCounts): string {
  const parts = [`${saved} new`, `${already_had} already saved`]
  for (const [reason, count] of Object.entries(skipped)) {
    parts.push(`${count} skipped (${reason})`)
  }
  return parts.join(', ')
}

export function formatDate(iso: string | null): string {
  if (!iso) return 'Unknown'
  return new Date(iso).toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  })
}

/** "Today", then "Dec 22". Older years include the year. */
export function shortDate(iso: string | null, now = new Date()): string {
  if (!iso) return 'Unknown'
  const date = new Date(iso)
  if (date.toDateString() === now.toDateString()) return 'Today'
  const sameYear = date.getFullYear() === now.getFullYear()
  return date.toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
    year: sameYear ? undefined : 'numeric',
  })
}

/** A date input value (YYYY-MM-DD) in the user's timezone. */
export function toDateInput(date: Date): string {
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

export function oneMonthBefore(date: Date): Date {
  const lastDay = new Date(date.getFullYear(), date.getMonth(), 0).getDate()
  return new Date(date.getFullYear(), date.getMonth() - 1, Math.min(date.getDate(), lastDay))
}

/** "tomorrow" or "in 3 days", for a YYYY-MM-DD date. */
export function daysAway(day: string, now = new Date()): string {
  const [year, month, date] = day.split('-').map(Number)
  const today = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate())
  const days = Math.round((Date.UTC(year, month - 1, date) - today) / 86_400_000)
  if (days <= 0) return 'today'
  return days === 1 ? 'tomorrow' : `in ${days} days`
}

/** Local midnight at the start of the day, or of a later day. */
export function startOfDay(value: string, daysLater = 0): string {
  const [year, month, day] = value.split('-').map(Number)
  return new Date(year, month - 1, day + daysLater).toISOString()
}

export function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : 'Something went wrong.'
}

export function outcome(game: { result: Color | 'draw'; color: Color }): 'Won' | 'Lost' | 'Draw' {
  if (game.result === 'draw') return 'Draw'
  return game.result === game.color ? 'Won' : 'Lost'
}
