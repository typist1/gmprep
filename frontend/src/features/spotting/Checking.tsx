import { useState } from 'react'
import { Check } from 'lucide-react'
import type { Color } from '../../api'
import { messageOf, shortDate } from '../../lib/format'
import { Board } from '../../components/Board'
import type { BoardArrow } from '../../components/Board'
import { EvalBar } from '../../components/EvalBar'
import { Line } from '../../components/Line'
import { evalText } from '../../lib/evals'
import { describeLine } from '../../lib/tree'
import { answer } from './api'
import type { Position, Result } from './api'
import { isRight, verdict } from './words'
import type { Answered } from './words'

interface Props {
  position: Position
  /** Whether the round ends after this one. */
  last: boolean
  onNext: (answered: Answered) => void
}

/** One move: is it safe? If not, the user plays the opponent's reply. */
export function Checking({ position, last, onNext }: Props) {
  const { color, san, uci } = position
  /** The user said it isn't safe and is looking for the reply. */
  const [doubting, setDoubting] = useState(false)
  /** What was sent: a reply, or null for "it's safe". */
  const [sent, setSent] = useState<{ uci: string | null; san: string } | null>(null)
  const [result, setResult] = useState<Result | null>(null)
  const [error, setError] = useState('')
  /** Moves of a line the user clicked, once there's an answer. */
  const [shown, setShown] = useState<string[]>([])

  const [played] = describeLine(position.fen_before, [uci])

  async function send(made: { uci: string | null; san: string }) {
    setSent(made)
    setError('')
    try {
      setResult(await answer(position.id, made.uci))
    } catch (problem) {
      setError(messageOf(problem))
    }
  }

  const claim = (reply: string) =>
    send({ uci: reply, san: describeLine(played.fen, [reply])[0].san })

  const judgement = result?.judgement ?? null
  // The user's own reply is only worth following when nothing better is known.
  const line = result?.line.length
    ? result.line
    : judgement && sent?.uci ? [sent.uci, ...judgement.reply].slice(0, 6) : []
  const moves = result ? shown : sent?.uci ? [sent.uci] : []
  const at = moves.length ? describeLine(played.fen, moves).at(-1)! : null
  const before = !doubting && !sent
  const arrows: BoardArrow[] = []
  if (before) arrows.push({ uci, color: 'primary' })
  if (result?.unsafe && !at) arrows.push({ uci: line[0], color: 'blunder' })

  // The saved eval is wrong when only the user saw the danger.
  const value = result && (result.unsafe && !result.tactic ? judgement : result)
  const answered = result && { position, result, reply: sent!.san }
  const words = answered && verdict(answered)

  const other: Color = color === 'white' ? 'black' : 'white'
  const player = (side: Color) => (
    <div className="player">
      <span>{position[side] ?? 'Unknown'}</span>
      <small>{position[`${side}_rating`] ?? 'No rating'}</small>
    </div>
  )
  const date = shortDate(position.date_played)

  return (
    <main className="review">
      <section className="board-side">
        {player(other)}
        <EvalBar value={value} orientation={color} hidden={!result} />
        <Board
          fen={at?.fen ?? (before ? position.fen_before : played.fen)}
          lastMove={at?.uci ?? (before ? position.last_move : uci)}
          label={null}
          orientation={color}
          arrows={arrows}
          animate
          locked={!doubting || !!sent}
          onMove={claim}
        />
        {player(color)}
      </section>
      <aside className="panel">
        {answered && words ? (
          <div className="answered">
            <div className="verdict">
              <div role="status">
                {isRight(answered) ? (
                  <h1 className="solved">
                    <Check size={20} aria-hidden="true" />
                    {words.title}
                  </h1>
                ) : (
                  <h1>{words.title}</h1>
                )}
                <p className="muted">{words.why}</p>
              </div>
              {line.length > 0 && (
                <>
                  <h2>{result!.unsafe ? 'How it gets punished' : `After ${sent!.san}`}</h2>
                  <Line
                    fen={played.fen}
                    moves={line}
                    score={evalText(result!.unsafe && result!.tactic ? result! : judgement!)}
                    orientation={color}
                    onPlay={setShown}
                  />
                </>
              )}
              <div className="actions spot-actions">
                <a
                  href={`#/games/${result!.game_id}/${result!.ply}`}
                  target="_blank"
                  rel="noreferrer"
                >
                  See the full game
                </a>
                {shown.length > 0 && (
                  <button type="button" onClick={() => setShown([])}>
                    Back to {san}
                  </button>
                )}
              </div>
            </div>
          </div>
        ) : (
          <div className="verdict">
            <h1 role="status">
              {sent?.uci
                ? `Checking ${sent.san}`
                : doubting ? `What's wrong with ${san}?` : `You're about to play ${san}`}
            </h1>
            <p className="muted">
              {doubting
                ? "Play your opponent's best answer."
                : 'Is it safe, or can your opponent punish it? About half of these moves are safe.'}
            </p>
            <dl className="facts">
              <dt>Game</dt>
              <dd>
                {position.time_class}, {date === 'Today' ? 'today' : date}
              </dd>
            </dl>
          </div>
        )}
        {error && <p className="error" role="alert">{error}</p>}
        <div className="nav at-end">
          {answered ? (
            <button type="button" className="go" autoFocus onClick={() => onNext(answered)}>
              {last ? 'See how it went' : 'Next move'}
            </button>
          ) : error ? (
            <button type="button" className="go" onClick={() => send(sent!)}>
              Try again
            </button>
          ) : sent ? null : (
            <>
              <button type="button" className="wide" onClick={() => send({ uci: null, san: '' })}>
                {doubting ? "It's safe after all" : "It's safe"}
              </button>
              {!doubting && (
                <button type="button" className="wide" onClick={() => setDoubting(true)}>
                  It isn't safe
                </button>
              )}
            </>
          )}
        </div>
      </aside>
    </main>
  )
}
