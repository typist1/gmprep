import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { Color } from '../../api'
import { describeLine } from '../../lib/tree'
import { useLiveEval } from '../../lib/useLiveEval'
import { START, addressOf, placeFrom, positionOf, sinceDay } from '../../lib/walk'
import type { Place, WalkPageName } from '../../lib/walk'
import type { Position } from './api'

const SLIDE_MS = 150

export type Walk = ReturnType<typeof useWalk>

/** Walking through moves on a page whose address always says what's on the board. */
export function useWalk(page: WalkPageName) {
  const [place, setPlace] = useState(() => {
    const { moves, ...rest } = placeFrom(location.hash)
    return { ...rest, moves, at: moves.length }
  })
  const [side, setSide] = useState<Color>(place.color)
  const [animate, setAnimate] = useState(true)
  const [visit, setVisit] = useState(0) // changes on every step
  const lastStep = useRef(0)

  const { color, type, days, moves: line, at, cut } = place
  const lineKey = line.join('-')
  const steps = useMemo(() => describeLine(START, lineKey ? lineKey.split('-') : []), [lineKey])
  const moves = line.slice(0, at)
  const here = moves.join('-')
  const step = at > 0 ? steps[at - 1] : null

  const go = useCallback((next: string[], to: number) => {
    const now = performance.now()
    const calm = !matchMedia('(prefers-reduced-motion: reduce)').matches
    setAnimate(calm && now - lastStep.current > SLIDE_MS)
    lastStep.current = now
    setVisit((count) => count + 1)
    setPlace((old) => ({ ...old, moves: next, at: to, cut: false }))
  }, [])

  /** Plays on from the board. Going a different way replaces what came after. */
  function play(more: string[]) {
    const known = line.slice(at, at + more.length).join() === more.join()
    go(known ? line : [...moves, ...more], at + more.length)
  }

  function change(filter: Partial<Pick<Place, 'color' | 'type' | 'days'>>) {
    setPlace((old) => ({ ...old, ...filter }))
    if (filter.color) setSide(filter.color)
  }

  useEffect(() => {
    // `here` is the part of the line that's on the board.
    const shown = here ? here.split('-') : []
    history.replaceState(null, '', addressOf({ color, type, days, moves: shown }, page))
  }, [color, type, days, here, page])

  // Links to this page while it's open, like the one in the top bar.
  useEffect(() => {
    function follow() {
      // The slash keeps opponent 1 apart from opponent 12.
      if (!`${location.hash.split('?')[0]}/`.startsWith(`#/${page}/`)) return
      const next = placeFrom(location.hash)
      setPlace({ ...next, at: next.moves.length })
      setSide(next.color)
      setVisit((count) => count + 1)
      history.replaceState(null, '', addressOf(next, page))
    }
    window.addEventListener('hashchange', follow)
    return () => window.removeEventListener('hashchange', follow)
  }, [page])

  return {
    page, color, type, days, cut, side, line, at, steps, moves, here, step, animate, visit,
    fen: step?.fen ?? START,
    since: sinceDay(days),
    myTurn: (at % 2 === 0) === (color === 'white'),
    go, play, change,
    flip: () => setSide((now) => (now === 'white' ? 'black' : 'white')),
  }
}

/** What a page knows about the positions that games reached. */
interface Known<P> {
  total: number
  positions: { [position: string]: P | undefined }
}

/** The position on the board in the page's games, and what Stockfish says about it. */
export function useWalkEval<P extends Pick<Position, 'eval'>>(walk: Walk, data: Known<P> | null) {
  const [engineOn, setEngineOn] = useState(false)
  const position = data?.positions[positionOf(walk.fen)]
  // Stockfish starts by itself where the games say nothing: off the played lines, and
  // for the eval bar in positions that aren't analyzed yet.
  const offPath = !!data && data.total > 0 && !position
  const showLines = engineOn || offPath
  const live = useLiveEval(walk.moves, showLines || (!!position && !position.eval))
  return {
    position, offPath, showLines, live, engineOn,
    value: live.result ?? position?.eval ?? null,
    toggle: () => setEngineOn(!engineOn),
  }
}
