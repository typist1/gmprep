import { useState } from 'react'

/** Makes a chart one tab stop where the arrow keys move between its marks. */
export function useChartFocus(marks: number) {
  const [active, setActive] = useState<number | null>(null)

  function onKeyDown(event: React.KeyboardEvent) {
    const last = marks - 1
    const at = active ?? 0
    const next = {
      ArrowRight: Math.min(last, at + 1),
      ArrowDown: Math.min(last, at + 1),
      ArrowLeft: Math.max(0, at - 1),
      ArrowUp: Math.max(0, at - 1),
      Home: 0,
      End: last,
    }[event.key]
    if (event.key === 'Escape') setActive(null)
    else if (next !== undefined) setActive(next)
    else return
    event.preventDefault()
  }

  const chart = {
    tabIndex: 0,
    onKeyDown,
    onFocus: (event: React.FocusEvent) =>
      event.currentTarget.matches(':focus-visible') && setActive((now) => now ?? 0),
    onBlur: () => setActive(null),
    onMouseLeave: () => setActive(null),
  }
  return { active, setActive, chart }
}
