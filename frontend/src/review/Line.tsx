import { useMemo, useState } from 'react'
import { createPortal } from 'react-dom'
import { Chessboard } from 'react-chessboard'
import type { Color, Label } from '../api'
import { SYMBOLS } from './labels'
import { describeLine, splitUci } from './tree'
import type { LineMove } from './tree'

interface Props {
  fen: string
  moves: string[]
  score: string
  best?: boolean
  orientation: Color
  /** Marks the first move with its symbol. */
  label?: Label | null
  /** Without this, moves only show their preview. */
  onPlay?: (moves: string[]) => void
}

/** An engine line. Pointing at a move previews it, and clicking plays the line up to it. */
export function Line({ fen, moves, score, best, orientation, label, onPlay }: Props) {
  const [preview, setPreview] = useState<{ index: number; box: DOMRect } | null>(null)
  const key = moves.join(' ')
  const line = useMemo(() => describeLine(fen, key.split(' ')), [fen, key])
  const shown = preview && line[preview.index]

  return (
    <div className="line">
      <b className={best ? 'text-best' : undefined}>{score}</b>
      <span onPointerLeave={() => setPreview(null)}>
        {line.map(({ san, number }, index) => {
          const show = (element: Element) =>
            setPreview({ index, box: element.getBoundingClientRect() })
          return (
            <button
              key={index}
              type="button"
              className={onPlay ? 'line-move' : 'line-move still'}
              onPointerEnter={(event) => event.pointerType === 'mouse' && show(event.currentTarget)}
              onFocus={(event) => event.currentTarget.matches(':focus-visible') && show(event.currentTarget)}
              onBlur={() => setPreview(null)}
              onClick={() => {
                setPreview(null)
                onPlay?.(moves.slice(0, index + 1))
              }}
            >
              {number}
              {san}
              {index === 0 && label && <b className={`text-${label}`}> {SYMBOLS[label]}</b>}
            </button>
          )
        })}
      </span>
      {shown && <Preview move={shown} box={preview.box} orientation={orientation} />}
    </div>
  )
}

const SIZE = 224
const GAP = 8

/** A small board next to the move, kept inside the window. */
function Preview({ move, box, orientation }: { move: LineMove; box: DOMRect; orientation: Color }) {
  const below = box.bottom + GAP
  const top = below + SIZE + GAP <= window.innerHeight ? below : box.top - GAP - SIZE
  const left = Math.max(GAP, Math.min(box.left, window.innerWidth - SIZE - GAP))
  const { from, to } = splitUci(move.uci)
  const highlight = { backgroundImage: 'var(--last-move)' }
  return createPortal(
    <div className="line-preview" style={{ top, left }} aria-hidden="true">
      <Chessboard
        options={{
          id: 'preview',
          position: move.fen,
          boardOrientation: orientation,
          animationDurationInMs: 0,
          allowDragging: false,
          showNotation: false,
          lightSquareStyle: { backgroundColor: 'var(--board-light)' },
          darkSquareStyle: { backgroundColor: 'var(--board-dark)' },
          squareStyles: { [from]: highlight, [to]: highlight },
        }}
      />
    </div>,
    document.body,
  )
}
