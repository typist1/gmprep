import { useEffect, useState } from 'react'
import { getAnalysis } from './api'
import type { AnalysisProgress } from './api'

const POLL_MS = 3000

interface Props {
  /** What a running import is doing, or empty. */
  importing: string
  onProgress: (stepsDone: number) => void
}

/** One slim line about importing and analyzing. Hidden when nothing is going on. */
export function AnalysisBar({ importing, onProgress }: Props) {
  const [progress, setProgress] = useState<AnalysisProgress | null>(null)

  useEffect(() => {
    let timer: number | undefined
    let stopped = false

    async function poll() {
      try {
        const latest = await getAnalysis()
        if (stopped) return
        setProgress(latest)
        onProgress(latest.analyzed + latest.checked)
        if (latest.pending === 0 && latest.checked === latest.analyzed) return // a new import starts this again
      } catch {
        // The game list already reports connection problems. Keep trying.
      }
      if (!stopped) timer = window.setTimeout(poll, POLL_MS)
    }

    poll()
    return () => {
      stopped = true
      window.clearTimeout(timer)
    }
  }, [onProgress])

  if (importing) {
    return (
      <div className="slim-bar">
        <p role="status">{importing}</p>
        <progress aria-label="Importing games" />
      </div>
    )
  }
  if (!progress) return null

  const { pending, analyzed, checked, failed, moves_done, moves_total, working } = progress
  const games = analyzed + pending
  const busy = checked < games
  const label = `Analyzing your games: ${checked} of ${games} done`
  // Half for the evals of all moves, half for the deeper look at the mistakes.
  const part = (moves_done / Math.max(1, moves_total) + checked / Math.max(1, games)) / 2

  return (
    <>
      {busy && (
        <div className="slim-bar">
          <p>
            <span>{label}</span>
            <span className="muted">
              {working ? (
                'You can open finished games now'
              ) : (
                <>
                  Paused. Start the worker in <code>backend/</code> with{' '}
                  <code>.venv/bin/python -m app.worker</code>
                </>
              )}
            </span>
          </p>
          <progress value={part} aria-label={label} />
        </div>
      )}
      {failed > 0 && (
        <p className="error">
          {failed} {failed === 1 ? 'game' : 'games'} could not be analyzed. You can still open{' '}
          {failed === 1 ? 'it' : 'them'}.
        </p>
      )}
    </>
  )
}
