import { useCallback, useEffect, useRef, useState } from 'react'
import { Check } from 'lucide-react'
import type { Color, Judgement } from '../../api'
import { Board } from '../../components/Board'
import type { BoardArrow } from '../../components/Board'
import { EvalBar } from '../../components/EvalBar'
import { Line } from '../../components/Line'
import { SessionBar } from '../../components/SessionBar'
import { clockText, evalText, spentText } from '../../lib/evals'
import { messageOf, shortDate } from '../../lib/format'
import { describeLine } from '../../lib/tree'
import { whyNot } from '../../lib/words'
import { choose } from './api'
import type { Position, Result } from './api'
import { verdictNow, verdictThen } from './round'
import type { Decided } from './round'

interface Props {
  position: Position
  /** How far today's session is, or empty outside of it. */
  progress: string
  /** Whether the round starts here. Only then the clock waits until the user is ready. */
  first: boolean
  /** Whether the round ends after this one. */
  last: boolean
  onNext: (decided: Decided) => void
}

/** What was played, or that the time ran out. */
interface Choice {
  uci: string | null
  san: string
  seconds: number
}

/** One position against the clock. In the first one the opponent only moves when the user is
 * ready. After that the clock runs as soon as a position shows. */
export function Deciding({ position, progress, first, last, onNext }: Props) {
  const { color, seconds: limit } = position
  /** When the clock started. Null until the user is ready. */
  const [startedAt, setStartedAt] = useState(() => (first ? null : performance.now()))
  const [choice, setChoice] = useState<Choice | null>(null)
  const [result, setResult] = useState<Result | null>(null)
  const [error, setError] = useState('')
  /** Moves of a line the user clicked, once there's an answer. */
  const [shown, setShown] = useState<string[]>([])
  const chosen = useRef(false) // a move and the end of the time can come together

  const send = useCallback(
    async (made: Choice) => {
      setError('')
      try {
        setResult(await choose(position.id, made.uci, made.seconds))
      } catch (problem) {
        setError(messageOf(problem))
      }
    },
    [position.id],
  )

  const decide = useCallback(
    (made: Choice) => {
      if (chosen.current) return
      chosen.current = true
      setChoice(made)
      send(made)
    },
    [send],
  )

  const thinking = startedAt !== null && !choice
  useEffect(() => {
    if (!thinking) return
    const left = startedAt + limit * 1000 - performance.now()
    const timer = window.setTimeout(() => decide({ uci: null, san: '', seconds: limit }), left)
    return () => window.clearTimeout(timer)
  }, [thinking, startedAt, limit, decide])

  function play(uci: string) {
    if (startedAt === null) return
    const seconds = Math.min(limit, (performance.now() - startedAt) / 1000)
    const [{ san }] = describeLine(position.fen_before, [uci])
    decide({ uci, san, seconds: Math.round(seconds * 10) / 10 })
  }

  const judgement = result?.judgement
  const best = result?.answer.best
  // Back to the position for the answer, unless the move was right.
  const moves = !result
    ? choice?.uci ? [choice.uci] : []
    : shown.length || !judgement?.correct ? shown : [choice!.uci!]
  const at = moves.length ? describeLine(position.fen_before, moves).at(-1)! : null
  const arrows: BoardArrow[] = []
  if (best && !at) arrows.push({ uci: best.move, color: 'best' })

  const other: Color = color === 'white' ? 'black' : 'white'
  const player = (side: Color) => (
    <div className="player">
      <span>{position[side] ?? 'Unknown'}</span>
      <small>{position[`${side}_rating`] ?? 'No rating'}</small>
      {side === color && (
        <Countdown startedAt={thinking ? startedAt : null} seconds={limit - (choice?.seconds ?? 0)} />
      )}
    </div>
  )

  const date = shortDate(position.date_played)
  return (
    <main className="review">
      <section className="board-side">
        {player(other)}
        <EvalBar
          value={best ? { ...best, win: color === 'white' ? best.win : 100 - best.win } : null}
          orientation={color}
          hidden={!result}
        />
        <Board
          key={choice && !choice.uci ? 'over' : 'on'} // closes a promotion that came too late
          fen={at?.fen ?? (startedAt === null ? position.fen_earlier : position.fen_before)}
          lastMove={at?.uci ?? (startedAt === null ? '' : position.last_move)}
          label={null}
          orientation={color}
          arrows={arrows}
          animate
          locked={!thinking}
          onMove={play}
        />
        {player(color)}
      </section>
      <aside className="panel">
        {progress && <SessionBar>{progress}</SessionBar>}
        {result ? (
          <div className="answered">
            <div className="verdict" role="status">
              {judgement?.correct ? (
                <h1 className="solved">
                  <Check size={20} aria-hidden="true" />
                  {choice!.san} {judgement.is_best ? 'is the best move' : 'works'}
                </h1>
              ) : (
                <h1>{judgement ? `${choice!.san} isn't it` : 'Out of time'}</h1>
              )}
              {judgement && !judgement.correct && (
                <p className="muted">
                  {why(judgement)}
                  {judgement.reply.length > 0 &&
                    ` Your opponent replies ${replyTo(position, choice!.uci!, judgement.reply[0])}.`}
                </p>
              )}
              <dl className="facts">
                <dt>Now</dt>
                <dd>
                  {judgement ? `${spentText(choice!.seconds)}, ` : ''}
                  {verdictNow(position, result)}
                </dd>
                <dt>In the game</dt>
                <dd>
                  {spentText(position.time_spent)}, {verdictThen(result)} ({result.answer.san})
                </dd>
              </dl>
              <h2>Best move</h2>
              <Line
                fen={position.fen_before}
                moves={result.answer.best.line}
                score={evalText(result.answer.best)}
                best
                orientation={color}
                onPlay={setShown}
              />
              {shown.length > 0 && (
                <div className="actions">
                  <button type="button" onClick={() => setShown([])}>
                    Back to the position
                  </button>
                </div>
              )}
            </div>
          </div>
        ) : (
          <div className="verdict">
            <h1 role="status">
              {choice
                ? choice.uci ? `Checking ${choice.san}` : 'Out of time'
                : thinking ? `${color === 'white' ? 'White' : 'Black'} to move` : 'Your opponent is about to move'}
            </h1>
            <p className="muted">
              {startedAt === null
                ? `Look at the position. Once they move, you have ${Math.round(limit)} seconds. After this one, the clock starts right away.`
                : 'There may be nothing special here. Just play a good move.'}
            </p>
            <dl className="facts">
              <dt>Game</dt>
              <dd>
                {position.time_class}, {date === 'Today' ? 'today' : date}
              </dd>
              <dt>Time you had left</dt>
              <dd>{clockText(position.time_left)}</dd>
              <dt>Time you spent</dt>
              <dd>{spentText(position.time_spent)}</dd>
            </dl>
          </div>
        )}
        {error && <p className="error" role="alert">{error}</p>}
        <div className="nav at-end">
          {result ? (
            <button
              type="button"
              className="go"
              autoFocus
              onClick={() => onNext({ position, result, san: choice!.san, seconds: choice!.seconds })}
            >
              {last ? 'See how it went' : 'Next position'}
            </button>
          ) : error ? (
            <button type="button" className="go" onClick={() => send(choice!)}>
              Try again
            </button>
          ) : startedAt === null ? (
            <button type="button" className="go" autoFocus onClick={() => setStartedAt(performance.now())}>
              I'm ready
            </button>
          ) : null}
        </div>
      </aside>
    </main>
  )
}

/** A puzzle's "a blunder too" would be wrong here: the game's move was often fine. */
const why = (judgement: Judgement) =>
  judgement.label === 'blunder' && !judgement.is_original
    ? 'That gives away too much.'
    : whyNot(judgement)

const replyTo = (position: Position, uci: string, reply: string) =>
  describeLine(position.fen_before, [uci, reply])[1].san

/** Runs while there's a start. Otherwise it stands still at `seconds`. */
function Countdown({ startedAt, seconds }: { startedAt: number | null; seconds: number }) {
  const [now, setNow] = useState(0)
  useEffect(() => {
    if (startedAt === null) return
    const timer = window.setInterval(() => setNow(performance.now()), 100)
    return () => window.clearInterval(timer)
  }, [startedAt])
  const passed = startedAt === null ? 0 : Math.max(0, now - startedAt) / 1000
  return (
    <time className={startedAt === null ? undefined : 'running'}>
      {clockText(Math.max(0, seconds - passed))}
    </time>
  )
}
