import { useEffect, useState } from 'react'
import { getAnalysis } from '../api'
import type { AnalysisProgress } from '../api'

const POLL_MS = 3000

/** Shows how far the worker is. Hidden when there is nothing to analyze. */
export function AnalysisBar({ onProgress }: { onProgress: (stepsDone: number) => void }) {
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

  if (!progress) return null

  const { pending, analyzed, checked, failed, moves_done, moves_total, working } = progress
  const firstStep = pending > 0
  const busy = firstStep || checked < analyzed
  if (!busy && failed === 0) return null

  const [done, total] = firstStep ? [moves_done, moves_total] : [checked, analyzed]
  const percent = total ? Math.floor((100 * done) / total) : 0

  return (
    <section>
      <h2>Analysis</h2>
      {busy && (
        <>
          <p id="analysis-step" className="step">
            {firstStep ? 'Step 1 of 2: evaluating moves' : 'Step 2 of 2: checking your mistakes'}
          </p>
          <progress value={done} max={total} aria-labelledby="analysis-step" />
          <p>
            {percent}% done.{' '}
            {firstStep
              ? `${analyzed} of ${analyzed + pending} games evaluated.`
              : `${checked} of ${analyzed} games checked.`}
          </p>
          {!working && (
            <p className="hint">
              The worker isn't running. Start it in <code>backend/</code> with{' '}
              <code>.venv/bin/python -m app.worker</code>
            </p>
          )}
        </>
      )}
      {failed > 0 && (
        <p className="error">
          {failed} {failed === 1 ? 'game' : 'games'} could not be analyzed.
        </p>
      )}
    </section>
  )
}
