import { useCallback, useEffect, useState } from 'react'
import { syncGames } from './api'
import { NO_NOTE, noteAfter, progressText } from './notes'

/** The server only looks every half hour. Asking more often picks up what a closed tab
 * left, and games that wait for the analysis. */
const ASK_MS = 5 * 60_000

/** Brings in new games while the app is open. `arrivals` goes up each time some came in. */
export function useSync() {
  const [running, setRunning] = useState('')
  const [note, setNote] = useState(NO_NOTE)
  const [arrivals, setArrivals] = useState(0)

  useEffect(() => {
    let stopped = false
    // The game list goes first. This also keeps React's double effects from asking twice.
    let timer = window.setTimeout(ask, 500)

    async function ask() {
      let saved = 0
      try {
        const done = await syncGames((count) => {
          saved = count
          setRunning(progressText(count))
        })
        saved = done.saved
        setNote((old) => noteAfter(old, done))
      } catch {
        // The game list already reports connection problems. This just asks again later.
      }
      setRunning('')
      if (saved > 0) setArrivals((count) => count + 1)
      if (!stopped) timer = window.setTimeout(ask, ASK_MS)
    }

    return () => {
      stopped = true
      window.clearTimeout(timer)
    }
  }, [])

  const clearNote = useCallback(() => setNote(NO_NOTE), [])
  return { running, note, arrivals, clearNote }
}
