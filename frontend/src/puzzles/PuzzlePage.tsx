import { useCallback, useEffect, useRef, useState } from 'react'
import { Check, ChevronLeft, ChevronRight, FlipVertical2 } from 'lucide-react'
import { getNextPuzzle, getPuzzle, hintPuzzle, revealPuzzle, tryPuzzle } from '../api'
import type { Color, Judgement, NextPuzzle, Puzzle, PuzzleAnswer } from '../api'
import { HeaderNote } from '../components/HeaderNote'
import { daysAway, messageOf, shortDate, toDateInput } from '../format'
import { Board } from '../review/Board'
import type { BoardArrow } from '../review/Board'
import { EvalBar } from '../review/EvalBar'
import { Line } from '../review/Line'
import { LiveLines } from '../review/LiveLines'
import { clockText, evalText } from '../review/evals'
import type { Eval } from '../review/evals'
import { describeLine, pieceOn } from '../review/tree'
import { useLiveEval } from '../review/useLiveEval'
import { clarityNote, consequence, severity, whyNot } from '../review/words'
import { getSessionPuzzle } from '../train/api'
import type { SessionPuzzle } from '../train/api'
import { IN_SESSION, inSession } from '../train/session'
import { SessionBar } from '../train/SessionBar'
import { filterFrom, filterName, filterQuery, isFiltered } from './filter'
import type { PuzzleFilter } from './filter'

const SLIDE_MS = 150

const today = () => toDateInput(new Date())

function idFromAddress(): number | null {
  const match = /^#\/puzzles\/(\d+)/.exec(location.hash)
  return match ? Number(match[1]) : null
}

/** Shows one puzzle after another, for as long as there are any. Opened from today's
 * session, it only shows the session's puzzles and then goes back there. */
export function PuzzlePage() {
  const [puzzle, setPuzzle] = useState<Puzzle | null>(null)
  const [filter, setFilter] = useState<PuzzleFilter>(() => filterFrom(location.hash))
  const [answered, setAnswered] = useState(false)
  const [training] = useState(() => inSession(location.hash))
  const [left, setLeft] = useState<NextPuzzle | SessionPuzzle | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  /** Loaded while the user reads the answer, so the next puzzle opens at once. */
  const upcoming = useRef<Promise<NextPuzzle> | null>(null)

  /** Changes with the filter, so answers about the previous one can be dropped. */
  const session = useRef(0)

  const ask = useCallback(
    (only: PuzzleFilter) => (training ? getSessionPuzzle() : getNextPuzzle(today(), only)),
    [training],
  )

  const show = useCallback((next: Puzzle | null, only: PuzzleFilter) => {
    if (!location.hash.startsWith('#/puzzles')) return // left while it was loading
    if (training && !next) {
      location.replace('#/train') // the back button would only lead here again
      return
    }
    setPuzzle(next)
    setAnswered(false)
    setLoading(false)
    history.replaceState(null, '', `#/puzzles${next ? `/${next.id}` : ''}${training ? IN_SESSION : filterQuery(only)}`)
  }, [training])

  useEffect(() => {
    let current = true
    const id = idFromAddress()
    const only = filterFrom(location.hash)
    const counts = ask(only)
    // A puzzle in the address wins. If it's gone, start with another one.
    const wanted = id === null ? null : getPuzzle(id).catch(() => null)
    Promise.all([counts, wanted]).then(
      ([next, asked]) => {
        if (!current) return
        setLeft(next)
        show(asked ?? next.puzzle, only)
      },
      (problem) => {
        if (!current) return
        setError(messageOf(problem))
        setLoading(false)
      },
    )
    return () => {
      current = false
    }
  }, [show, ask])

  const prepareNext = useCallback(() => {
    setAnswered(true)
    const asked = session.current
    const loading = ask(filter)
    upcoming.current = loading
    loading.then(
      (next) => {
        if (session.current === asked) setLeft(next)
      },
      () => {
        if (session.current === asked) upcoming.current = null // asked again when wanted
      },
    )
  }, [ask, filter])

  const goNext = useCallback(async () => {
    setError('')
    const asked = session.current
    try {
      const next = await (upcoming.current ?? ask(filter))
      if (session.current !== asked) return
      upcoming.current = null
      setLeft(next)
      show(next.puzzle, filter)
    } catch (problem) {
      setError(messageOf(problem))
    }
  }, [show, ask, filter])

  /** Back to all puzzles. The one on the board stays. */
  async function clearFilter() {
    const asked = ++session.current
    upcoming.current = null
    setFilter({})
    setError('')
    history.replaceState(null, '', puzzle ? `#/puzzles/${puzzle.id}` : '#/puzzles')
    try {
      const next = await getNextPuzzle(today(), {})
      if (session.current !== asked) return
      setLeft(next)
      if (!puzzle) show(next.puzzle, {})
    } catch (problem) {
      if (session.current === asked) setError(messageOf(problem))
    }
  }

  const filtered = isFiltered(filter)
  const steps = left && 'session' in left ? left.session : null
  const count = left && left.total > 0 && !training ? `${left.due} to review, ${left.fresh} new` : ''

  if (puzzle) {
    return (
      <>
        <HeaderNote>{count}</HeaderNote>
        <Solving
          key={puzzle.id}
          puzzle={puzzle}
          pageError={error}
          practicing={filtered ? filterName(filter, answered) : ''}
          onShowAll={clearFilter}
          session={steps}
          onAnswered={prepareNext}
          onNext={goNext}
        />
      </>
    )
  }
  if (loading) {
    return (
      <main className="review loading" aria-busy="true" aria-label="Loading puzzle">
        <section className="board-side">
          <div className="player" />
          <div className="eval-bar skeleton" />
          <div className="board skeleton" />
          <div className="player" />
        </section>
        <aside className="panel skeleton" />
      </main>
    )
  }
  return (
    <main className="page">
      {error ? (
        <div className="empty">
          <p className="error" role="alert">{error}</p>
          <button type="button" className="go" onClick={goNext}>
            Try again
          </button>
        </div>
      ) : filtered ? (
        <div className="empty">
          <h1>{left?.total ? "You're caught up on these" : 'No puzzles match this'}</h1>
          {left?.next_due && (
            <p className="muted">The next one comes back {daysAway(left.next_due)}.</p>
          )}
          <button type="button" className="go" onClick={clearFilter}>
            Practice all puzzles
          </button>
        </div>
      ) : left?.total ? (
        <div className="empty">
          <h1>You're all caught up</h1>
          <p className="muted">
            {left.next_due && `The next puzzle comes back ${daysAway(left.next_due)}. `}
            New ones come from the games you import.
          </p>
          <a href="#/">Go to your games</a>
        </div>
      ) : (
        <div className="empty">
          <h1>No puzzles yet</h1>
          <p className="muted">They're made from your own mistakes, once your games are analyzed.</p>
          <a href="#/">Go to your games</a>
        </div>
      )}
    </main>
  )
}

interface Tried {
  uci: string
  san: string
  fen: string
  /** Null while it is being checked. */
  judgement: Judgement | null
}

interface SolvingProps {
  puzzle: Puzzle
  pageError: string
  /** What the filter is called, or empty without one. */
  practicing: string
  onShowAll: () => void
  /** How far today's session is, or null outside of it. */
  session: SessionPuzzle['session'] | null
  onAnswered: () => void
  onNext: () => void
}

function Solving({
  puzzle, pageError, practicing, onShowAll, session, onAnswered, onNext,
}: SolvingProps) {
  const [tried, setTried] = useState<Tried | null>(null)
  const [answer, setAnswer] = useState<PuzzleAnswer | null>(null)
  const [comesBack, setComesBack] = useState('')
  const [hint, setHint] = useState('') // a square
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [side, setSide] = useState<Color>(puzzle.color)
  /** Moves played from the puzzle once it's answered, and how many are on the board. */
  const [line, setLine] = useState<{ moves: string[]; at: number }>({ moves: [], at: 0 })
  const [animate, setAnimate] = useState(true)
  const lastStep = useRef(0)
  const [startedAt, setStartedAt] = useState(() => performance.now())

  const judgement = tried?.judgement ?? null
  const flip = () => setSide((now) => (now === 'white' ? 'black' : 'white'))

  function finish(found: PuzzleAnswer) {
    setAnswer(found)
    onAnswered()
  }

  async function play(uci: string) {
    const { san, fen } = describeLine(puzzle.fen_before, [uci])[0]
    const seconds = Math.round((performance.now() - startedAt) / 100) / 10
    setError('')
    setBusy(true)
    setTried({ uci, san, fen, judgement: null })
    try {
      const result = await tryPuzzle(puzzle.id, uci, seconds, today())
      setTried({ uci, san, fen, judgement: result.judgement })
      setComesBack(result.next_due)
      if (result.answer) {
        setLine({ moves: [uci], at: 1 })
        finish(result.answer)
      }
    } catch (problem) {
      setTried(null)
      setError(messageOf(problem))
    } finally {
      setBusy(false)
    }
  }

  function retry() {
    setTried(null)
    setStartedAt(performance.now())
  }

  async function askHint() {
    setError('')
    setBusy(true)
    try {
      const result = await hintPuzzle(puzzle.id, today())
      setHint(result.square)
      setComesBack(result.next_due)
    } catch (problem) {
      setError(messageOf(problem))
    } finally {
      setBusy(false)
    }
  }

  async function reveal() {
    setError('')
    setBusy(true)
    try {
      const result = await revealPuzzle(puzzle.id, today())
      setTried(null)
      setComesBack(result.next_due)
      finish(result.answer)
    } catch (problem) {
      setError(messageOf(problem))
    } finally {
      setBusy(false)
    }
  }

  // The answer itself: the move that solved it, or the puzzle's position.
  const solvedWith = tried && judgement?.correct ? tried.uci : null
  const shown = answer ? line.moves.slice(0, line.at) : []
  const away = !!answer && shown.join() !== (solvedWith ?? '')
  const live = useLiveEval([...(answer?.moves_before ?? []), ...shown], away)
  const position = shown.length ? describeLine(puzzle.fen_before, shown).at(-1)! : null

  const goTo = useCallback((moves: string[], at: number) => {
    const now = performance.now()
    const calm = !matchMedia('(prefers-reduced-motion: reduce)').matches
    setAnimate(calm && now - lastStep.current > SLIDE_MS)
    lastStep.current = now
    setLine({ moves, at })
  }, [])

  /** Plays on from the board. Going a different way replaces what came after. */
  function explore(moves: string[]) {
    const ahead = line.moves.slice(line.at, line.at + moves.length)
    const known = ahead.join() === moves.join()
    goTo(known ? line.moves : [...shown, ...moves], line.at + moves.length)
  }

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.ctrlKey || event.metaKey || event.altKey) return
      const key = event.key.toLowerCase()
      if (key === 'f') flip()
      else if (!answer) return
      else if (key === 'n') onNext()
      else if (key === 'arrowleft') goTo(line.moves, Math.max(0, line.at - 1))
      else if (key === 'arrowright') goTo(line.moves, Math.min(line.moves.length, line.at + 1))
      else if (key === 'home') goTo(line.moves, 0)
      else if (key === 'end') goTo(line.moves, line.moves.length)
      else return
      event.preventDefault()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [answer, onNext, goTo, line])

  const nextName = session && session.done >= session.total ? 'Finish puzzles' : 'Next puzzle'
  const best = answer?.move.top_moves?.[0]
  const arrows: BoardArrow[] = []
  if (away) {
    if (live.result?.lines.length) arrows.push({ uci: live.result.lines[0].move, color: 'best' })
  } else if (answer && !solvedWith && best) {
    arrows.push({ uci: best.move, color: 'best' })
  }
  if (judgement && !judgement.correct && judgement.reply.length) {
    arrows.push({ uci: judgement.reply[0], color: 'blunder' })
  }

  // No eval before the answer, since it would be a hint.
  let value: Eval | null = null
  if (away) value = live.result
  else if (answer && solvedWith) value = judgement
  else if (answer && best) {
    value = { ...best, win: puzzle.color === 'white' ? best.win : 100 - best.win }
  }

  const player = (color: Color) => (
    <div className="player">
      <span>{puzzle[color] ?? 'Unknown'}</span>
      <small>{puzzle[`${color}_rating`] ?? 'No rating'}</small>
      {color === side && ( // always at the bottom, whichever way the board faces
        <button type="button" className="icon" onClick={flip} title="Flip board (F)" aria-label="Flip board">
          <FlipVertical2 size={18} />
        </button>
      )}
    </div>
  )

  return (
    <main className="review">
      <section className="board-side">
        {player(side === 'white' ? 'black' : 'white')}
        <EvalBar value={value} orientation={side} hidden={!answer} />
        <Board
          fen={answer ? (position?.fen ?? puzzle.fen_before) : (tried?.fen ?? puzzle.fen_before)}
          lastMove={(answer ? position?.uci : tried?.uci) ?? puzzle.last_move ?? ''}
          label={answer ? null : (judgement?.label ?? null)}
          orientation={side}
          arrows={arrows}
          animate={animate}
          hint={answer || tried ? undefined : hint}
          locked={busy || (!!tried && !answer)}
          onMove={(uci) => (answer ? explore([uci]) : play(uci))}
        />
        {player(side)}
      </section>
      <aside className="panel">
        {session && (
          <SessionBar>
            {session.done} of {session.total} puzzles done
          </SessionBar>
        )}
        {practicing && (
          <div className="practicing">
            <small>Practicing: {practicing}</small>
            <button type="button" onClick={onShowAll}>
              Show all puzzles
            </button>
          </div>
        )}
        {answer ? (
          <div className="answered">
            <Answer
              puzzle={puzzle}
              answer={answer}
              tried={tried}
              onPlay={(moves) => goTo(moves, moves.length)}
            />
            {line.moves.length === 0 || (!away && line.moves.length === 1) ? (
              <p className="muted explore">Play any move on the board to test it with Stockfish.</p>
            ) : (
              <div className="explore">
                <div className="explore-top">
                  <h2>Your line</h2>
                  <button type="button" className="icon" onClick={() => goTo(line.moves, line.at - 1)} disabled={line.at === 0} title="Back (left arrow)" aria-label="Back">
                    <ChevronLeft size={18} />
                  </button>
                  <button type="button" className="icon" onClick={() => goTo(line.moves, line.at + 1)} disabled={line.at === line.moves.length} title="Next (right arrow)" aria-label="Next move">
                    <ChevronRight size={18} />
                  </button>
                </div>
                <p className="your-line">
                  {describeLine(puzzle.fen_before, line.moves).map(({ san, number }, index) => (
                    <button
                      key={index}
                      type="button"
                      className="line-move"
                      aria-current={line.at === index + 1 ? 'step' : undefined}
                      onClick={() => goTo(line.moves, index + 1)}
                    >
                      {number}
                      {san}
                    </button>
                  ))}
                </p>
                {away ? (
                  <LiveLines
                    live={live}
                    fen={position?.fen ?? puzzle.fen_before}
                    orientation={side}
                    onPlay={explore}
                  />
                ) : null}
              </div>
            )}
          </div>
        ) : tried ? (
          <div className="verdict" role="status">
            {judgement ? (
              <>
                <h1>{tried.san} isn't it</h1>
                <p className="muted">
                  {whyNot(judgement)}
                  {judgement.reply.length > 0 &&
                    ` Your opponent replies ${describeLine(tried.fen, judgement.reply)[0].san}.`}
                </p>
              </>
            ) : (
              <h1>Checking {tried.san}</h1>
            )}
          </div>
        ) : (
          <Question puzzle={puzzle} hint={hint} />
        )}
        {(error || pageError) && (
          <p className="error" role="alert">{error || pageError}</p>
        )}
        {comesBack && <p className="comes-back">This puzzle comes back {daysAway(comesBack)}.</p>}
        <div className={comesBack ? 'nav' : 'nav at-end'}>
          {answer ? (
            <>
              <a className="wide" href={`#/games/${answer.game_id}/${answer.move.ply}`}>
                See the full game
              </a>
              <button type="button" className="go" onClick={onNext} title={`${nextName} (N)`} autoFocus>
                {nextName}
              </button>
            </>
          ) : (
            <>
              {!tried && (
                <button
                  type="button"
                  className="wide"
                  onClick={askHint}
                  disabled={busy || !!hint}
                  title="Shows which piece to move. Counts as a miss."
                >
                  Hint
                </button>
              )}
              <button type="button" className="wide" onClick={reveal} disabled={busy}>
                Show answer
              </button>
              {judgement && (
                <button type="button" className="go" onClick={retry} disabled={busy} autoFocus>
                  Try again
                </button>
              )}
            </>
          )}
        </div>
      </aside>
    </main>
  )
}

function spent(seconds: number): string {
  if (seconds < 1) return 'less than a second'
  const whole = Math.round(seconds)
  if (whole < 60) return whole === 1 ? '1 second' : `${whole} seconds`
  return `${Math.floor(whole / 60)}m ${whole % 60}s`
}

function Question({ puzzle, hint }: { puzzle: Puzzle; hint: string }) {
  const date = shortDate(puzzle.date_played)
  return (
    <div className="verdict">
      <h1>{puzzle.color === 'white' ? 'White' : 'Black'} to move</h1>
      <p className="muted">Find something better than what you played.</p>
      {hint && (
        <p className="text-best" role="status">
          Hint: move your {pieceOn(puzzle.fen_before, hint)}.
        </p>
      )}
      <dl className="facts">
        <dt>Game</dt>
        <dd>
          {puzzle.time_class ?? 'Unknown type'}, {date === 'Today' ? 'today' : date}
        </dd>
        <dt>Time you had left</dt>
        <dd>{clockText(puzzle.time_left)}</dd>
        <dt>Time you spent</dt>
        <dd>{puzzle.time_spent === null ? 'No clock data' : spent(puzzle.time_spent)}</dd>
      </dl>
    </div>
  )
}

/** The result, the best moves, and what went wrong in the game. */
function Answer({
  puzzle, answer, tried, onPlay,
}: {
  puzzle: Puzzle
  answer: PuzzleAnswer
  tried: Tried | null
  onPlay: (moves: string[]) => void
}) {
  const { move } = answer
  const fen = puzzle.fen_before
  const top = move.top_moves ?? []
  const bestSan = top.length ? describeLine(fen, [top[0].move])[0].san : ''
  const found = tried?.judgement
  return (
    <div className="verdict" role="status">
      {found ? (
        <>
          <h1 className="solved">
            <Check size={20} aria-hidden="true" />
            {tried.san} {found.is_best ? 'is the best move' : 'works'}
          </h1>
          <p className="muted">
            {found.is_best ? 'You found it.' : `Just about as good as ${bestSan}, the top choice.`}
          </p>
        </>
      ) : (
        <>
          <h1>{bestSan} is the best move</h1>
          <p className="muted">You'll get another go at this one.</p>
        </>
      )}
      <h2>Best moves</h2>
      {top
        .filter((line) => line.move !== move.uci)
        .map((line) => (
          <Line
            key={line.move}
            fen={fen}
            moves={line.line}
            score={evalText(line)}
            best
            orientation={puzzle.color}
            onPlay={onPlay}
          />
        ))}
      <h2>What you played in the game</h2>
      <Line
        fen={fen}
        moves={[move.uci, ...(move.punishing_line ?? []).slice(0, 5)]}
        score={evalText({ cp: move.cp_after, mate: move.mate_after })}
        label={move.label}
        orientation={puzzle.color}
        onPlay={onPlay}
      />
      {move.label && move.label !== 'good' && (
        <p className="muted afterword">
          That was {severity(move.label, move.win_lost ?? 0)}. {consequence(move, true)} {clarityNote(move)}
        </p>
      )}
    </div>
  )
}
