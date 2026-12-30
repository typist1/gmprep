import { useCallback, useEffect, useRef, useState } from 'react'
import type { Color } from '../../api'

const SLIDE_MS = 150

/** Which of the played moves is on the board, and which way the board faces. The arrow keys
 * step through them once it's `over`. */
export function useSteps(count: number, color: Color, over: boolean) {
  /** How many moves are on the board. Only less than all of them once it's over. */
  const [at, setAt] = useState(count)
  const [animate, setAnimate] = useState(true)
  const [side, setSide] = useState<Color>(color)
  const lastStep = useRef(0)

  const flip = useCallback(() => setSide((now) => (now === 'white' ? 'black' : 'white')), [])

  /** For a new move, which always slides. */
  const show = useCallback((next: number) => {
    setAnimate(true)
    setAt(next)
  }, [])

  const goTo = useCallback((next: number) => {
    const now = performance.now()
    const calm = !matchMedia('(prefers-reduced-motion: reduce)').matches
    setAnimate(calm && now - lastStep.current > SLIDE_MS)
    lastStep.current = now
    setAt(next)
  }, [])

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.ctrlKey || event.metaKey || event.altKey) return
      const key = event.key.toLowerCase()
      if (key === 'f') flip()
      else if (!over) return
      else if (key === 'arrowleft') goTo(Math.max(0, at - 1))
      else if (key === 'arrowright') goTo(Math.min(count, at + 1))
      else if (key === 'home') goTo(0)
      else if (key === 'end') goTo(count)
      else return
      event.preventDefault()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [over, goTo, flip, at, count])

  return { at, show, goTo, animate, side, flip }
}
