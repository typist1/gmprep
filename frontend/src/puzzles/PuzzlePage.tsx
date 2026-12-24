import { useCallback, useEffect, useRef, useState } from 'react'
import { Check, FlipVertical2 } from 'lucide-react'
import { getNextPuzzle, getPuzzle, revealPuzzle, tryPuzzle } from '../api'
import type { Color, Judgement, NextPuzzle, Puzzle, PuzzleAnswer } from '../api'
import { daysAway, messageOf, shortDate, toDateInput } from '../format'
import { Board } from '../review/Board'
import type { BoardArrow } from '../review/Board'
import { Line } from '../review/Line'
import { clockText, evalText } from '../review/evals'
import { describeLine } from '../review/tree'
import { consequence, severity, whyNot } from '../review/words'

const today = () => toDateInput(new Date())

function idFromAddress(): number | null {
  const match = /^#\/puzzles\/(\d+)/.exec(location.hash)
  return match ? Number(match[1]) : null
}

/** Shows one puzzle after another, for as long as there are any. */
export function PuzzlePage({ onCount }: { onCount: (text: string) => void }) {
  const [puzzle, setPuzzle] = useState<Puzzle | null>(null)
  const [left, setLeft] = useState<NextPuzzle | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  /** Loaded while the user reads the answer, so the next puzzle opens at once. */
  const upcoming = useRef<Promise<NextPuzzle> | null>(null)

  const show = useCallback((next: Puzzle | null) => {
    if (!location.hash.startsWith('#/puzzles')) return // left while it was loading
    setPuzzle(next)
    setLoading(false)
    history.replaceState(null, '', next ? `#/puzzles/${next.id}` : '#/puzzles')
  }, [])

  useEffect(() => {
    let current = true
    const id = idFromAddress()
    const counts = getNextPuzzle(today())
    // A puzzle in the address wins. If it's gone, start with another one.
    const wanted = id === null ? null : getPuzzle(id).catch(() => null)
    Promise.all([counts, wanted]).then(
      ([next, asked]) => {
        if (!current) return
        setLeft(next)
        show(asked ?? next.puzzle)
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
  }, [show])

  useEffect(() => {
    onCount(left && left.total > 0 ? `${left.due} to review, ${left.fresh} new` : '')
  }, [left, onCount])

  const prepareNext = useCallback(() => {
    const loading = getNextPuzzle(today())
    upcoming.current = loading
    loading.then(setLeft, () => {
      upcoming.current = null // asked again when the user wants it
    })
  }, [])

  const goNext = useCallback(async () => {
    setError('')
    try {
      const next = await (upcoming.current ?? getNextPuzzle(today()))
      upcoming.current = null
      setLeft(next)
      show(next.puzzle)
    } catch (problem) {
      setError(messageOf(problem))
    }
  }, [show])

  if (puzzle) {
    return (
      <Solving
        key={puzzle.id}
        puzzle={puzzle}
        pageError={error}
        onAnswered={prepareNext}
        onNext={goNext}
      />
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
  onAnswered: () => void
  onNext: () => void
}

function Solving({ puzzle, pageError, onAnswered, onNext }: SolvingProps) {
  const [tried, setTried] = useState<Tried | null>(null)
  const [answer, setAnswer] = useState<PuzzleAnswer | null>(null)
  const [comesBack, setComesBack] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [side, setSide] = useState<Color>(puzzle.color)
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
      if (result.answer) finish(result.answer)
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

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.ctrlKey || event.metaKey || event.altKey) return
      const key = event.key.toLowerCase()
      if (key === 'f') flip()
      else if (key === 'n' && answer) onNext()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [answer, onNext])

  const best = answer?.move.top_moves?.[0]
  const arrows: BoardArrow[] = []
  if (answer && !tried && best) arrows.push({ uci: best.move, color: 'best' })
  if (judgement && !judgement.correct && judgement.reply.length) {
    arrows.push({ uci: judgement.reply[0], color: 'blunder' })
  }

  // No eval before the answer, since it would be a hint.
  let win: number | null = null
  if (answer) {
    win = judgement?.win ?? (best ? (puzzle.color === 'white' ? best.win : 100 - best.win) : null)
  }

  const player = (color: Color) => (
    <div className="player">
      <span>{puzzle[color] ?? 'Unknown'}</span>
      <small>{puzzle[`${color}_rating`] ?? 'No rating'}</small>
      {color === puzzle.color && (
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
        <div
          className={`eval-bar ${side === 'black' ? 'flipped' : ''} ${win === null ? 'empty' : ''}`}
          aria-hidden="true"
        >
          {win !== null && <i style={{ height: `${win}%` }} />}
        </div>
        <Board
          fen={tried?.fen ?? puzzle.fen_before}
          lastMove={tried?.uci ?? puzzle.last_move ?? ''}
          label={judgement?.label ?? null}
          orientation={side}
          arrows={arrows}
          animate
          locked={busy || !!tried || !!answer}
          onMove={play}
        />
        {player(side)}
      </section>
      <aside className="panel">
        {answer ? (
          <Answer puzzle={puzzle} answer={answer} tried={tried} />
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
          <Question puzzle={puzzle} />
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
              <button type="button" className="go" onClick={onNext} title="Next puzzle (N)" autoFocus>
                Next puzzle
              </button>
            </>
          ) : (
            <>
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

function Question({ puzzle }: { puzzle: Puzzle }) {
  const date = shortDate(puzzle.date_played)
  return (
    <div className="verdict">
      <h1>{puzzle.color === 'white' ? 'White' : 'Black'} to move</h1>
      <p className="muted">Find something better than what you played.</p>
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
function Answer({ puzzle, answer, tried }: { puzzle: Puzzle; answer: PuzzleAnswer; tried: Tried | null }) {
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
          />
        ))}
      <h2>What you played in the game</h2>
      <Line
        fen={fen}
        moves={[move.uci, ...(move.punishing_line ?? []).slice(0, 5)]}
        score={evalText({ cp: move.cp_after, mate: move.mate_after })}
        label={move.label}
        orientation={puzzle.color}
      />
      {move.label && move.label !== 'good' && (
        <p className="muted afterword">
          That was {severity(move.label, move.win_lost ?? 0)}. {consequence(move, true)}
        </p>
      )}
    </div>
  )
}
