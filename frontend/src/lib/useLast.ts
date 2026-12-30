import { useEffect, useState } from 'react'

const shown = new Map<string, unknown>()

/** Taken out while it's tried, and only put back once the page could show it. So one that an
 * update of the app can't show anymore breaks the page once, not every time. */
function takeOut(key: string): unknown {
  if (!shown.has(key)) {
    try {
      const text = localStorage.getItem(key)
      localStorage.removeItem(key)
      if (text) shown.set(key, JSON.parse(text))
    } catch {
      // Without storage the page just loads like the first time.
    }
  }
  return shown.get(key) ?? null
}

/** Like useState for what a page loaded, but it starts with what was there last time, also
 * after closing the browser. `fits` says if that still belongs to what is asked for now.
 * The page has to load it again anyway, and show that it's doing so. */
export function useLast<T>(page: string, fits: (last: T) => boolean) {
  const key = `gmprep.${page}`
  const [value, setValue] = useState<T | null>(() => {
    const last = takeOut(key) as T | null
    return last && fits(last) ? last : null
  })
  useEffect(() => {
    if (value === null) return
    shown.set(key, value)
    try {
      localStorage.setItem(key, JSON.stringify(value))
    } catch {
      // Full or turned off. It's still there until the page is closed.
    }
  }, [key, value])
  return [value, setValue] as const
}
