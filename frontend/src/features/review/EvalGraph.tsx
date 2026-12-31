import { useState } from 'react'
import { evalText, phaseStarts, savedEval } from '../../lib/evals'
import { SYMBOLS } from '../../lib/labels'
import type { ReviewGame } from './api'

interface Props {
  game: ReviewGame
  ply: number
  onJump: (ply: number) => void
}

/** Click to jump. The move list next to it offers the same with the keyboard. */
export function EvalGraph({ game, ply, onJump }: Props) {
  const [hover, setHover] = useState<number | null>(null)
  const { moves } = game
  const x = (at: number) => (100 * at) / moves.length

  const points = moves.flatMap((move) => {
    const saved = savedEval(moves, move.ply)
    return saved ? [{ move, x: x(move.ply), y: 100 - saved.win }] : []
  })
  const waiting = game.status === 'pending' && (
    // The part without evals yet. It fills up from the left while the worker is on it.
    <div
      className={game.analyzing ? 'waiting now' : 'waiting'}
      style={{ left: `${points.at(-1)?.x ?? 0}%` }}
    />
  )
  if (points.length === 0) return <div className="graph">{waiting}</div>
  const start = savedEval(moves, 0)?.win ?? 50
  const line = [`0,${100 - start}`, ...points.map((p) => `${p.x},${p.y}`)].join(' ')
  const dots = points.filter(
    ({ move }) => move.color === game.color && move.label && move.label !== 'good',
  )
  const phases = phaseStarts(moves).map((start, index, all) => {
    const end = all[index + 1]?.ply ?? moves.length
    return { ...start, x: x(start.ply), width: x(end - start.ply) }
  })

  function plyAt(event: React.MouseEvent): number {
    const box = event.currentTarget.getBoundingClientRect()
    const at = Math.round(((event.clientX - box.left) / box.width) * moves.length)
    return Math.max(0, Math.min(moves.length, at))
  }

  const shown = hover === null || hover === 0 ? null : moves[hover - 1]
  const shownEval = shown && savedEval(moves, shown.ply)

  return (
    <div
      className="graph"
      role="img"
      aria-label="White's winning chances through the game"
      onMouseMove={(event) => setHover(plyAt(event))}
      onMouseLeave={() => setHover(null)}
      onClick={(event) => onJump(plyAt(event))}
    >
      <svg viewBox="0 0 100 100" preserveAspectRatio="none">
        <polygon points={`0,100 ${line} ${points[points.length - 1].x},100`} />
        <line className="middle" x1="0" x2="100" y1="50" y2="50" />
        {phases.map(({ phase, ply: start, x: left }) =>
          start > 0 && <line key={phase} className="phase" x1={left} x2={left} y1="0" y2="100" />,
        )}
        <polyline points={line} />
        <line className="here" x1={x(ply)} x2={x(ply)} y1="0" y2="100" />
        {/* Round line ends make the dots. A circle would be stretched along with the graph. */}
        {dots.map(({ move, x: left, y: top }) => (
          <path key={move.ply} className={`dot ${move.label}`} d={`M${left},${top}h0.001`} />
        ))}
      </svg>
      {waiting}
      {phases.map(
        ({ phase, x: left, width }) =>
          // A very short phase keeps its line but has no room for its name.
          width >= 6 && (
            <span key={phase} className="phase-name" style={{ left: `${left}%` }}>
              {phase}
            </span>
          ),
      )}
      {shown && (
        <div className="tip" style={{ left: `${Math.max(16, Math.min(84, x(shown.ply)))}%` }}>
          {Math.ceil(shown.ply / 2)}
          {shown.color === 'white' ? '. ' : '... '}
          {shown.san}
          {shown.label && SYMBOLS[shown.label]} {shownEval && evalText(shownEval)}
        </div>
      )}
    </div>
  )
}
