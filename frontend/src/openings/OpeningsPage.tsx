import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight, Cpu, FlipVertical2,
} from 'lucide-react'
import type { Color, TimeClass } from '../api'
import { messageOf, toDateInput } from '../format'
import { practiceLink } from '../puzzles/filter'
import { Board } from '../review/Board'
import type { BoardArrow } from '../review/Board'
import { EvalBar } from '../review/EvalBar'
import { LiveLines } from '../review/LiveLines'
import { describeLine } from '../review/tree'
import { useLiveEval } from '../review/useLiveEval'
import { getOpenings, openingsPath } from './api'
import type { Openings } from './api'
import { GamesHere, Moves, OpeningList, Path, RepeatHere, RepeatList, Summary } from './parts'
import { MAX_PLY, START, addressOf, leftAt, moveNumber, placeFrom, positionOf, sinceDay } from './walk'
import type { Place } from './walk'
import './openings.css'

const SLIDE_MS = 150
const PERIODS = [30, 90, 365]

interface Loaded {
  path: string
  data: Openings
}

/** Kept after leaving, so coming Back from a game shows the page at once. */
let remembered: Loaded | null = null

/** Loads the openings behind a filter. Null while another filter's are still loaded. */
function useOpenings(path: string) {
  const [loaded, setLoaded] = useState(remembered)
  const [problem, setProblem] = useState({ path: '', message: '' })
  const [tries, setTries] = useState(0)

  useEffect(() => {
    let current = true
    getOpenings(path, toDateInput(new Date())).then(
      (data) => {
        if (!current) return
        remembered = { path, data }
        setLoaded(remembered)
        setProblem({ path: '', message: '' })
      },
      (error) => current && setProblem({ path, message: messageOf(error) }),
    )
    return () => {
      current = false
    }
  }, [path, tries])

  return {
    data: loaded?.path === path ? loaded.data : null,
    error: problem.path === path ? problem.message : '',
    retry: () => setTries((count) => count + 1),
  }
}

/** The user's own openings. The address always says what's on the board. */
export function OpeningsPage() {
  const [place, setPlace] = useState(() => {
    const { moves, ...rest } = placeFrom(location.hash)
    return { ...rest, moves, at: moves.length }
  })
  const [side, setSide] = useState<Color>(place.color)
  const [engineOn, setEngineOn] = useState(false)
  const [animate, setAnimate] = useState(true)
  const [revealed, setRevealed] = useState('') // the line whose better move is shown
  const lastStep = useRef(0)

  const { color, type, days, moves: line, at, cut } = place
  const lineKey = line.join('-')
  const steps = useMemo(() => describeLine(START, lineKey ? lineKey.split('-') : []), [lineKey])
  const moves = line.slice(0, at)
  const here = moves.join('-')
  const step = at > 0 ? steps[at - 1] : null
  const fen = step?.fen ?? START

  const since = sinceDay(days)
  const { data, error, retry } = useOpenings(openingsPath({ color, timeClass: type, since }))
  const position = data?.positions[positionOf(fen)]
  const before = at > 0 ? data?.positions[positionOf(steps[at - 2]?.fen ?? START)] : undefined
  const played = before?.moves.find((move) => move.uci === step?.uci)

  const go = useCallback((next: string[], to: number) => {
    const now = performance.now()
    const calm = !matchMedia('(prefers-reduced-motion: reduce)').matches
    setAnimate(calm && now - lastStep.current > SLIDE_MS)
    lastStep.current = now
    setRevealed('')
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
    history.replaceState(null, '', addressOf({ color, type, days, moves: shown }))
  }, [color, type, days, here])

  // Links to this page while it's open, like the one in the top bar.
  useEffect(() => {
    function follow() {
      if (!location.hash.startsWith('#/openings')) return
      const next = placeFrom(location.hash)
      setPlace({ ...next, at: next.moves.length })
      setSide(next.color)
      setRevealed('')
      history.replaceState(null, '', addressOf(next))
    }
    window.addEventListener('hashchange', follow)
    return () => window.removeEventListener('hashchange', follow)
  }, [])

  const favorite = position?.moves[0]?.uci
  const canGoOn = at < line.length || !!favorite
  const goOn = () => {
    if (at < line.length) go(line, at + 1)
    else if (favorite) go([...line, favorite], at + 1)
  }

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.ctrlKey || event.metaKey || event.altKey) return
      if ((event.target as HTMLElement).closest('input, textarea, select, dialog')) return
      const key = event.key.toLowerCase()
      if (key === 'f') setSide((now) => (now === 'white' ? 'black' : 'white'))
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

  // Stockfish starts by itself where the games say nothing: off the played lines, and
  // for the eval bar in positions that aren't analyzed yet.
  const offPath = !!data && data.total > 0 && !position
  const showLines = engineOn || offPath
  const live = useLiveEval(moves, showLines || (!!position && !position.eval))
  const value = live.result ?? position?.eval ?? null

  const showBetter = !!position?.better && revealed === (here || 'start')
  const arrows: BoardArrow[] = []
  if (showLines) {
    if (live.result?.lines.length) arrows.push({ uci: live.result.lines[0].move, color: 'best' })
  } else if (showBetter) {
    arrows.push({ uci: position.better!.line[0], color: 'best' })
  }

  const strip = (which: Color) => (
    <div className="player">
      <span>{which === color ? 'You' : 'Your opponents'}</span>
      {which === side && ( // always at the bottom, whichever way the board faces
        <>
          <button
            type="button"
            className="icon"
            onClick={() => setSide(side === 'white' ? 'black' : 'white')}
            title="Flip board (F)"
            aria-label="Flip board"
          >
            <FlipVertical2 size={18} />
          </button>
          <button
            type="button"
            className="icon"
            onClick={() => setEngineOn(!engineOn)}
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

  function details() {
    if (error && !data) {
      return (
        <div className="empty">
          <p className="error" role="alert">{error}</p>
          <button type="button" onClick={retry}>Try again</button>
        </div>
      )
    }
    if (!data) return <div className="loading openings-loading" aria-busy="true" aria-label="Loading openings" />
    if (data.all_games === 0) {
      return (
        <div className="empty">
          <p>No games yet. Import some from Chess.com or Lichess.</p>
          <a href="#/">Go to your games</a>
        </div>
      )
    }
    if (data.total === 0) {
      return (
        <div className="empty">
          <p>You have no games as {color === 'white' ? 'White' : 'Black'} that match this.</p>
          {(type || days) && (
            <button type="button" onClick={() => change({ type: null, days: null })}>
              Clear filters
            </button>
          )}
        </div>
      )
    }
    const path = <Path steps={steps} at={at} onGo={(to) => go(line, to)} />
    if (!position) {
      const left = leftAt(data, [START, ...steps.map((move) => move.fen)], moves)
      const from = left.move
      const name = from && `${moveNumber(left.at + 1)}${from.san}`
      let text = 'None of your games went this way.'
      if (from?.games === 1) text = `Only one of your games had ${name}.`
      else if (from && at >= MAX_PLY) text = 'This page stops after move 15.'
      else if (from) text = 'Too few of your games went on from here.'
      return (
        <>
          <h1>{from ? 'The end of your games here' : 'New territory'}</h1>
          {path}
          <p className="muted">{text}</p>
          {from && <GamesHere data={data} visits={[[from.newest, left.at + 1]]} title="The newest one" />}
          <section>
            <LiveLines live={live} fen={fen} orientation={side} onPlay={play} />
          </section>
        </>
      )
    }
    const myTurn = (at % 2 === 0) === (color === 'white')
    return (
      <>
        <h1>{at === 0 ? `Your games as ${color === 'white' ? 'White' : 'Black'}` : (position.name ?? 'Unnamed opening')}</h1>
        {at > 0 && path}
        <Summary results={position} />
        {cut && (
          <p className="muted" role="status">
            The address had a move that can't be played, so the line stops here.
          </p>
        )}
        {error && <p className="error" role="alert">{error}</p>}
        {showLines && (
          <section>
            <LiveLines live={live} fen={fen} orientation={side} onPlay={play} />
          </section>
        )}
        {at === 0 && (
          <>
            <OpeningList openings={data.openings} onOpen={(next) => go(next, next.length)} />
            <RepeatList repeats={data.repeats} onOpen={(next) => go(next, next.length)} />
          </>
        )}
        {myTurn && at > 0 && (
          <RepeatHere
            position={position}
            fen={fen}
            orientation={side}
            shown={showBetter}
            onShow={() => setRevealed(here || 'start')}
            onPlay={play}
          />
        )}
        <Moves moves={position.moves} ply={at + 1} mine={myTurn} onPlay={(uci) => play([uci])} />
        {at > 0 && <GamesHere key={here} data={data} visits={position.visits} title="Games from here" />}
      </>
    )
  }

  const puzzles = position?.puzzles ?? 0
  const practice = practiceLink({
    color,
    time_class: type ?? undefined,
    since: since ?? undefined,
    position: positionOf(fen),
    max_ply: String(MAX_PLY),
  })

  return (
    <main className="review">
      <section className="board-side">
        {strip(side === 'white' ? 'black' : 'white')}
        <EvalBar value={value} orientation={side} />
        <Board
          fen={fen}
          lastMove={step?.uci ?? ''}
          label={played?.label ?? null}
          orientation={side}
          arrows={arrows}
          animate={animate}
          onMove={(uci) => play([uci])}
        />
        {strip(side)}
      </section>
      <aside className="panel openings">
        <div className="picks">
          <div className="switch" role="group" aria-label="Your color">
            {(['white', 'black'] as const).map((name) => (
              <button
                key={name}
                type="button"
                aria-pressed={color === name}
                onClick={() => change({ color: name })}
              >
                {name}
              </button>
            ))}
          </div>
          <select
            aria-label="Game type"
            value={type ?? ''}
            onChange={(event) => change({ type: (event.target.value || null) as TimeClass | null })}
          >
            <option value="">All types</option>
            {[...new Set([...(data?.time_classes ?? []), ...(type ? [type] : [])])].map((name) => (
              <option key={name} value={name}>{name[0].toUpperCase() + name.slice(1)}</option>
            ))}
          </select>
          <select
            aria-label="Period"
            value={days ?? ''}
            onChange={(event) => change({ days: Number(event.target.value) || null })}
          >
            <option value="">Any time</option>
            {[...new Set([...PERIODS, ...(days ? [days] : [])])].map((count) => (
              <option key={count} value={count}>{count === 365 ? 'Last year' : `${count} days`}</option>
            ))}
          </select>
        </div>
        <div className="details" key={here}>{details()}</div>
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
          <button type="button" className="go" title="Puzzles from games that went through this position, up to move 15" disabled={!puzzles} onClick={() => (location.hash = practice)}>
            {puzzles === 0 ? 'No puzzles here' : puzzles === 1 ? 'Practice this one' : `Practice these ${puzzles}`}
          </button>
        </div>
      </aside>
    </main>
  )
}
