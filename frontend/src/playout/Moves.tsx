import { useEffect, useRef } from 'react'
import type { Label } from '../api'
import { named } from '../repertoire/choices'
import { SYMBOLS } from '../review/labels'
import type { LineMove } from '../review/tree'

interface Props {
  line: LineMove[]
  /** The first move's. */
  ply: number
  at: number
  /** Null while it's being played, when the moves are only there to read. */
  onGo: ((at: number) => void) | null
  labelOf?: (index: number) => Label | null
}

/** What was played from the starting position. */
export function Moves({ line, ply, at, onGo, labelOf }: Props) {
  const list = useRef<HTMLParagraphElement>(null)

  // Keeps the current move in view, without moving the page.
  useEffect(() => {
    const box = list.current?.closest('.answered')
    const current = list.current?.querySelector('[aria-current]')
    if (!box || !current || box.scrollHeight <= box.clientHeight) return
    const [view, move] = [box.getBoundingClientRect(), current.getBoundingClientRect()]
    if (move.top < view.top || move.bottom > view.bottom) {
      box.scrollTop += move.top - view.top - view.height / 2
    }
  }, [at])

  if (!line.length) return null
  return (
    <div className="explore">
      <h2>{onGo ? 'The moves. Click one to see it' : 'The moves'}</h2>
      <p className="your-line" ref={list}>
        {line.map(({ san }, index) => {
          const label = labelOf?.(index)
          return (
            <button
              key={index}
              type="button"
              className="line-move"
              disabled={!onGo}
              aria-current={at === index + 1 ? 'step' : undefined}
              onClick={() => onGo?.(index + 1)}
            >
              {(ply + index) % 2 || index === 0 ? named({ ply: ply + index, san }) : san}
              {label && SYMBOLS[label] && <b className={`text-${label}`}>{SYMBOLS[label]}</b>}
            </button>
          )
        })}
      </p>
    </div>
  )
}
