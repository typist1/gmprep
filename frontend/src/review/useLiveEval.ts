import { useEffect, useState } from 'react'
import { evaluate } from '../api'
import type { LiveEval } from '../api'
import { messageOf } from '../format'

/** So stepping quickly doesn't start Stockfish on every position. */
const WAIT_MS = 150

interface Live {
  key: string
  result: LiveEval | null
  error: string
}

/** Runs live Stockfish on the position after `moves` while `enabled`. */
export function useLiveEval(moves: string[], enabled: boolean) {
  const key = moves.join(' ')
  const [live, setLive] = useState<Live>({ key: '', result: null, error: '' })

  useEffect(() => {
    if (!enabled) return
    const stop = new AbortController()
    const timer = window.setTimeout(() => {
      evaluate(
        key ? key.split(' ') : [],
        stop.signal,
        (result) => {
          if (!stop.signal.aborted) setLive({ key, result, error: '' })
        },
      ).catch((problem) => {
        if (!stop.signal.aborted) setLive({ key, result: null, error: messageOf(problem) })
      })
    }, WAIT_MS)
    return () => {
      window.clearTimeout(timer)
      stop.abort()
    }
  }, [key, enabled])

  return enabled && live.key === key ? live : { key, result: null, error: '' }
}
