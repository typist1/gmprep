import type { ImportCounts } from './api'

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

/** A date input value (YYYY-MM-DD) in the user's timezone. */
export function toDateInput(date: Date): string {
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

export function oneMonthBefore(date: Date): Date {
  const lastDay = new Date(date.getFullYear(), date.getMonth(), 0).getDate()
  return new Date(date.getFullYear(), date.getMonth() - 1, Math.min(date.getDate(), lastDay))
}

/** Local midnight at the start of the day, or of a later day. */
export function startOfDay(value: string, daysLater = 0): string {
  const [year, month, day] = value.split('-').map(Number)
  return new Date(year, month - 1, day + daysLater).toISOString()
}

export function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : 'Something went wrong.'
}
