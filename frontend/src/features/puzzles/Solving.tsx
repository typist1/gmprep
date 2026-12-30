import { useCallback, useEffect, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight, FlipVertical2 } from 'lucide-react'
import type { Color, EngineLine, Judgement } from '../../api'
import { Board } from '../../components/Board'
import type { BoardArrow } from '../../components/Board'
import { EvalBar } from '../../components/EvalBar'
import { LiveLines } from '../../components/LiveLines'
import { SessionBar } from '../../components/SessionBar'
import type { Eval } from '../../lib/evals'
import { daysAway, messageOf, toDateInput } from '../../lib/format'
import { describeLine } from '../../lib/tree'
import { useLiveEval } from '../../lib/useLiveEval'
import { whyNot } from '../../lib/words'
import { PuzzleNote } from '../notes/PuzzleNote'
import type { SessionPuzzle } from '../training/api'
import { Answer } from './Answer'
import { hintPuzzle, revealPuzzle, tryPuzzle } from './api'
import type { Puzzle, PuzzleAnswer } from './api'
import { Question } from './Question'

const SLIDE_MS = 150

const today = () => toDateInput(new Date())

export interface Tried {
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

/** One puzzle: finding the move, any moves that have to follow it, and then the answer. */
export function Solving({
  puzzle, pageError, practicing, onShowAll, session, onAnswered, onNext,
}: SolvingProps) {
  /** The right moves found so far with the opponent's replies, when the puzzle goes on. */
  const [path, setPath] = useState<string[]>([])
  const [tried, setTried] = useState<Tried | null>(null)
  const [answer, setAnswer] = useState<PuzzleAnswer | null>(null)
  /** What came next, if the answer was shown in the middle of the line. */
  const [missed, setMissed] = useState<EngineLine | null>(null)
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
  const reached = path.length ? describeLine(puzzle.fen_before, path).at(-1)! : null
  const asked = reached?.fen ?? puzzle.fen_before
  const flip = () => setSide((now) => (now === 'white' ? 'black' : 'white'))

  function finish(found: PuzzleAnswer) {
    setAnswer(found)
    onAnswered()
  }

  async function play(uci: string) {
    const { san, fen } = describeLine(asked, [uci])[0]
    const seconds = Math.round((performance.now() - startedAt) / 100) / 10
    setError('')
    setBusy(true)
    setTried({ uci, san, fen, judgement: null })
    try {
      const result = await tryPuzzle(puzzle.id, path, uci, seconds, today())
      if (result.reply !== null) {
        setPath([...path, uci, result.reply])
        setHint('')
        retry()
        return
      }
      setTried({ uci, san, fen, judgement: result.judgement })
      setComesBack(result.next_due)
      if (result.answer) {
        setLine({ moves: [...path, uci], at: path.length + 1 })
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
      const result = await hintPuzzle(puzzle.id, path, today())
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
      const result = await revealPuzzle(puzzle.id, path, today())
      setTried(null)
      setMissed(result.next_move)
      setLine({ moves: path, at: path.length })
      setComesBack(result.next_due)
      finish(result.answer)
    } catch (problem) {
      setError(messageOf(problem))
    } finally {
      setBusy(false)
    }
  }

  // The answer itself: the position after the last right move.
  const solved = !!judgement?.correct
  const found = solved ? [...path, tried!.uci] : path
  const shown = answer ? line.moves.slice(0, line.at) : []
  const away = !!answer && shown.join() !== found.join()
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
      if ((event.target as HTMLElement).closest('input, textarea')) return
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
  const best = missed ?? answer?.move.top_moves?.[0]
  const arrows: BoardArrow[] = []
  if (away) {
    if (live.result?.lines.length) arrows.push({ uci: live.result.lines[0].move, color: 'best' })
  } else if (answer && !solved && best) {
    arrows.push({ uci: best.move, color: 'best' })
  }
  if (judgement && !judgement.correct && judgement.reply.length) {
    arrows.push({ uci: judgement.reply[0], color: 'blunder' })
  }

  // No eval before the answer, since it would be a hint.
  let value: Eval | null = null
  if (away) value = live.result
  else if (answer && solved) value = judgement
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
          fen={answer ? (position?.fen ?? puzzle.fen_before) : (tried?.fen ?? asked)}
          lastMove={(answer ? position?.uci : (tried?.uci ?? reached?.uci)) ?? puzzle.last_move ?? ''}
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
              path={path}
              tried={tried}
              missed={missed}
              onPlay={(moves) => goTo(moves, moves.length)}
            />
            <PuzzleNote
              puzzle={puzzle}
              answer={answer}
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
                  {whyNot(judgement, path.length === 0)}
                  {judgement.reply.length > 0 &&
                    ` Your opponent replies ${describeLine(tried.fen, judgement.reply)[0].san}.`}
                </p>
              </>
            ) : (
              <h1>Checking {tried.san}</h1>
            )}
          </div>
        ) : (
          <Question puzzle={puzzle} path={path} hint={hint} />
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
