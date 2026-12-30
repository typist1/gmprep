import { useEffect } from 'react'
import type { ReactNode } from 'react'
import {
  ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight, Cpu, FlipVertical2,
} from 'lucide-react'
import type { Color, Label, TimeClass } from '../../api'
import { Board } from '../../components/Board'
import type { BoardArrow } from '../../components/Board'
import { EvalBar } from '../../components/EvalBar'
import { addressOf } from '../../lib/walk'
import type { Walk, useWalkEval } from './useWalk'

const PERIODS = [30, 90, 365]
const TABS = [
  { page: 'openings', name: 'What I played' },
  { page: 'repertoire', name: 'My repertoire' },
] as const

interface Props {
  walk: Walk
  look: ReturnType<typeof useWalkEval>
  data: { time_classes: TimeClass[] } | null
  /** What stands above the filters. Without it, the tabs of the openings pages. */
  top?: ReactNode
  /** Who plays the other color. */
  them?: string
  label: Label | null
  arrows: BoardArrow[]
  /** The move the right arrow plays at the end of the line. */
  next?: string
  /** The button next to the arrows. */
  action: ReactNode
  children: ReactNode
}

/** The board, filters and buttons of a page that walks through moves. */
export function WalkLayout({
  walk, look, data, top, them = 'Your opponents', label, arrows, next, action, children,
}: Props) {
  const { page, color, type, days, side, line, at, moves, here, step, fen, animate, go, flip } = walk
  const { offPath, showLines, engineOn, toggle } = look
  const canGoOn = at < line.length || !!next
  const goOn = () => {
    if (at < line.length) go(line, at + 1)
    else if (next) go([...line, next], at + 1)
  }

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.ctrlKey || event.metaKey || event.altKey) return
      if ((event.target as HTMLElement).closest('input, textarea, select, dialog')) return
      const key = event.key.toLowerCase()
      if (key === 'f') flip()
      else if (key === 'arrowleft') go(line, Math.max(0, at - 1))
      else if (key === 'arrowright') goOn()
      else if (key === 'home') go(line, 0)
      else if (key === 'end') go(line, line.length)
      else return
      event.preventDefault()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  const strip = (which: Color) => (
    <div className="player">
      <span>{which === color ? 'You' : them}</span>
      {which === side && ( // always at the bottom, whichever way the board faces
        <>
          <button
            type="button"
            className="icon"
            onClick={flip}
            title="Flip board (F)"
            aria-label="Flip board"
          >
            <FlipVertical2 size={18} />
          </button>
          <button
            type="button"
            className="icon"
            onClick={toggle}
            aria-pressed={showLines}
            disabled={offPath}
            title={
              offPath
                ? 'Stockfish is always on here'
                : engineOn ? 'Turn off live Stockfish' : 'Turn on live Stockfish'
            }
            aria-label="Live Stockfish"
          >
            <Cpu size={18} />
          </button>
        </>
      )}
    </div>
  )

  return (
    <main className="review">
      <section className="board-side">
        {strip(side === 'white' ? 'black' : 'white')}
        <EvalBar value={look.value} orientation={side} />
        <Board
          fen={fen}
          lastMove={step?.uci ?? ''}
          label={label}
          orientation={side}
          arrows={arrows}
          animate={animate}
          onMove={(uci) => walk.play([uci])}
        />
        {strip(side)}
      </section>
      <aside className="panel openings">
        {top ?? (
          <nav className="tabs" aria-label="Openings">
            {TABS.map((tab) => (
              <a
                key={tab.page}
                href={addressOf({ color, type, days, moves }, tab.page)}
                aria-current={tab.page === page ? 'page' : undefined}
              >
                {tab.name}
              </a>
            ))}
          </nav>
        )}
        <div className="picks">
          <div className="switch" role="group" aria-label="Your color">
            {(['white', 'black'] as const).map((name) => (
              <button
                key={name}
                type="button"
                aria-pressed={color === name}
                onClick={() => walk.change({ color: name })}
              >
                {name}
              </button>
            ))}
          </div>
          <select
            aria-label="Game type"
            value={type ?? ''}
            onChange={(event) => walk.change({ type: (event.target.value || null) as TimeClass | null })}
          >
            <option value="">All types</option>
            {[...new Set([...(data?.time_classes ?? []), ...(type ? [type] : [])])].map((name) => (
              <option key={name} value={name}>{name[0].toUpperCase() + name.slice(1)}</option>
            ))}
          </select>
          <select
            aria-label="Period"
            value={days ?? ''}
            onChange={(event) => walk.change({ days: Number(event.target.value) || null })}
          >
            <option value="">Any time</option>
            {[...new Set([...PERIODS, ...(days ? [days] : [])])].map((count) => (
              <option key={count} value={count}>{count === 365 ? 'Last year' : `${count} days`}</option>
            ))}
          </select>
        </div>
        <div className="details" key={here}>{children}</div>
        <div className="nav">
          <button type="button" onClick={() => go(line, 0)} disabled={at === 0} title="Start (Home)" aria-label="Start">
            <ChevronsLeft size={18} />
          </button>
          <button type="button" onClick={() => go(line, at - 1)} disabled={at === 0} title="Back (left arrow)" aria-label="Back">
            <ChevronLeft size={18} />
          </button>
          <button type="button" onClick={goOn} disabled={!canGoOn} title="Next, or the most played move (right arrow)" aria-label="Next move">
            <ChevronRight size={18} />
          </button>
          <button type="button" onClick={() => go(line, line.length)} disabled={at === line.length} title="End of the line (End)" aria-label="End of the line">
            <ChevronsRight size={18} />
          </button>
          {action}
        </div>
      </aside>
    </main>
  )
}
