/** "Dec 24" for a YYYY-MM-DD day, with the year if it isn't this one. */
export function dayName(day: string, now = new Date()): string {
  const [year, month, date] = day.split('-').map(Number)
  return new Date(year, month - 1, date).toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
    year: year === now.getFullYear() ? undefined : 'numeric',
  })
}

/** "Dec 15 to Dec 19", or one day. */
export function daysText({ from, to }: { from: string; to: string }): string {
  return from === to ? dayName(from) : `${dayName(from)} to ${dayName(to)}`
}

/** 0.0912 is "9.1" in 100. */
export const per100 = (rate: number): string => String(+(100 * rate).toFixed(1))

/** Days since 1970, so distances on a time axis are right across clock changes. */
export const dayNumber = (day: string): number => Date.parse(`${day}T00:00:00Z`) / 86_400_000

/** Round values with at most 4 steps that reach past both ends. */
export function ticks(low: number, high: number): number[] {
  const step = [1, 2, 5, 10, 20, 25, 50, 100, 200, 500].find(
    (size) => Math.ceil(high / size) - Math.floor(low / size) <= 4,
  ) ?? 1000
  const start = Math.floor(low / step)
  const end = Math.max(start + 1, Math.ceil(high / step))
  return Array.from({ length: end - start + 1 }, (_, index) => (start + index) * step)
}
