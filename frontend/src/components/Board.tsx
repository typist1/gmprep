import { useState } from 'react'
import { Chess } from 'chess.js'
import type { Square } from 'chess.js'
import { Chessboard, defaultPieces } from 'react-chessboard'
import type { Color, Label } from '../api'
import { SYMBOLS } from '../lib/labels'
import { splitUci } from '../lib/tree'

const PIECE_NAMES = { q: 'Queen', r: 'Rook', b: 'Bishop', n: 'Knight' } as const

export interface BoardArrow {
  uci: string
  /** `primary` is the user's own choice, not Stockfish's. */
  color: 'best' | 'blunder' | 'primary'
}

interface Props {
  fen: string
  lastMove: string
  label: Label | null
  orientation: Color
  arrows: BoardArrow[]
  animate: boolean
  /** Ignores moves, for example while one is being checked. */
  locked?: boolean
  /** A square to point out. */
  hint?: string
  onMove: (uci: string) => void
}

/** Accepts legal moves by dragging or clicking. */
export function Board({ fen, lastMove, label, orientation, arrows, animate, locked, hint, onMove }: Props) {
  // Both remember their position, so they stop counting once the board changes.
  const [selected, setSelected] = useState({ fen: '', square: '' })
  const [promotion, setPromotion] = useState({ fen: '', move: '' })

  const chess = new Chess(fen)
  const from = selected.fen === fen ? selected.square : ''
  const targets = from ? chess.moves({ square: from as Square, verbose: true }) : []

  function tryMove(start: string, end: string): boolean {
    const move = chess
      .moves({ square: start as Square, verbose: true })
      .find((candidate) => candidate.to === end)
    if (!move) return false
    setSelected({ fen: '', square: '' })
    if (move.promotion) setPromotion({ fen, move: start + end })
    else onMove(start + end)
    return !move.promotion
  }

  const squareStyles: Record<string, React.CSSProperties> = {}
  const shade = (square: string, image: string) => {
    const now = squareStyles[square]?.backgroundImage
    squareStyles[square] = { backgroundImage: now ? `${image}, ${now}` : image }
  }
  if (lastMove) {
    const { from: start, to: end } = splitUci(lastMove)
    for (const square of [start, end]) shade(square, 'var(--last-move)')
  }
  if (hint) shade(hint, 'var(--hint-square)')
  if (from) shade(from, 'var(--selected-square)')
  for (const move of targets) shade(move.to, 'var(--legal-square)')

  const symbol = label ? SYMBOLS[label] : ''
  const landed = lastMove && splitUci(lastMove).to
  const column = landed ? landed.charCodeAt(0) - 97 : 0
  const row = landed ? 8 - Number(landed[1]) : 0
  const flipped = orientation === 'black'

  const choosing = promotion.fen === fen ? promotion.move : ''

  return (
    <div className="board">
      <Chessboard
        options={{
          id: 'review',
          position: fen,
          boardOrientation: orientation,
          // Not showAnimations: false. That leaves pieces shifted if a slide was cut short.
          animationDurationInMs: animate ? 150 : 0,
          lightSquareStyle: { backgroundColor: 'var(--board-light)' },
          darkSquareStyle: { backgroundColor: 'var(--board-dark)' },
          lightSquareNotationStyle: { color: 'var(--board-ink)' },
          darkSquareNotationStyle: { color: 'var(--board-ink)' },
          alphaNotationStyle: { fontSize: '13px', position: 'absolute', bottom: 0, right: 4 },
          numericNotationStyle: { fontSize: '13px', position: 'absolute', top: 0, left: 4 },
          dropSquareStyle: { boxShadow: 'inset 0 0 0 4px var(--primary)' },
          squareStyles,
          arrows: arrows.map(({ uci, color }) => ({
            startSquare: uci.slice(0, 2),
            endSquare: uci.slice(2, 4),
            color: `var(--${color})`,
          })),
          canDragPiece: ({ piece }) => !locked && piece.pieceType[0] === chess.turn(),
          onPieceDrop: ({ sourceSquare, targetSquare }) =>
            !!targetSquare && tryMove(sourceSquare, targetSquare),
          onSquareClick: ({ piece, square }) => {
            if (locked) return
            if (from && tryMove(from, square)) return
            const mine = piece?.pieceType[0] === chess.turn() && square !== from
            setSelected({ fen, square: mine ? square : '' })
          },
        }}
      />
      {symbol && (
        <div
          className={`tag bg-${label}`}
          style={{
            left: `${((flipped ? 7 - column : column) + 1) * 12.5}%`,
            top: `${(flipped ? 7 - row : row) * 12.5}%`,
          }}
          aria-hidden="true"
        >
          {symbol}
        </div>
      )}
      {choosing && (
        <div className="promotion" role="group" aria-label="Promote to">
          {(['q', 'r', 'b', 'n'] as const).map((piece) => (
            <button
              key={piece}
              type="button"
              autoFocus={piece === 'q'}
              aria-label={PIECE_NAMES[piece]}
              title={PIECE_NAMES[piece]}
              onClick={() => {
                setPromotion({ fen: '', move: '' })
                onMove(choosing + piece)
              }}
            >
              {defaultPieces[`${chess.turn()}${piece.toUpperCase()}`]()}
            </button>
          ))}
          <button type="button" onClick={() => setPromotion({ fen: '', move: '' })}>
            Cancel
          </button>
        </div>
      )}
    </div>
  )
}
