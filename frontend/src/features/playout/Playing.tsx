import { useState } from 'react'
import { Check, FlipVertical2 } from 'lucide-react'
import type { Color } from '../../api'
import { daysAway, messageOf, shortDate } from '../../lib/format'
import { named } from '../../lib/choices'
import { Board } from '../../components/Board'
import type { BoardArrow } from '../../components/Board'
import { EvalBar } from '../../components/EvalBar'
import { clockText } from '../../lib/evals'
import { describeLine } from '../../lib/tree'
import { SessionBar } from '../../components/SessionBar'
import { resign, sendMove } from './api'
import type { Exercise, Over } from './api'
import { Moves } from './Moves'
import { RESULTS, story, turnAt, whatItDid, winFor, worstTurn } from './turns'
import type { Turn } from './turns'
import { forget, keep, unfinished } from './unfinished'
import { useSteps } from './useSteps'

interface Props {
  exercise: Exercise
  pageError: string
  /** Opened from today's session, which asks for one position. */
  training: boolean
  onSkip: () => void
  onNext: () => void
}

/** One position, played to the end and then looked back at. */
export function Playing({ exercise, pageError, training, onSkip, onNext }: Props) {
  const { color } = exercise
  const start: Turn = { eval: exercise.start, label: null, best: exercise.best_move }
  const [game, setGame] = useState(
    () => unfinished(exercise) ?? { moves: [], turns: [start], practice: false },
  )
  const [over, setOver] = useState<Over | null>(null)
  const [comesBack, setComesBack] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const { moves, turns, practice } = game
  const { at, show, goTo, animate, side, flip } = useSteps(moves.length, color, !!over)
  const line = describeLine(exercise.fen_before, moves)
  const position = at ? line[at - 1] : null
  /** Stockfish didn't answer, so the user's move is still waiting. */
  const unanswered = !over && !busy && moves.length % 2 === 1

  function finish(result: Over) {
    forget()
    setOver(result)
    if (result.next_due) setComesBack(result.next_due)
  }

  async function send(played: string[]) {
    setError('')
    setBusy(true)
    setGame({ ...game, moves: played })
    show(played.length)
    try {
      const wins = turns.map((turn) => winFor(color, turn.eval))
      const answer = await sendMove({ exercise, moves: played, practice }, wins)
      const latest = {
        moves: answer.reply ? [...played, answer.reply] : played,
        turns: [...turns, { eval: answer.eval, label: answer.label, best: answer.best }],
        practice,
      }
      setGame(latest)
      show(latest.moves.length)
      if (answer.over) finish(answer.over)
      else keep(exercise, latest)
    } catch (problem) {
      setError(messageOf(problem))
    } finally {
      setBusy(false)
    }
  }

  async function giveUp() {
    setError('')
    setBusy(true)
    try {
      finish(await resign({ exercise, moves, practice }))
    } catch (problem) {
      setError(messageOf(problem))
    } finally {
      setBusy(false)
    }
  }

  /** Goes back to the position before one of the user's moves. The first one starts over. */
  function retryFrom(turn: number, unsaved: boolean) {
    const count = 2 * (turn - 1)
    const again = { moves: moves.slice(0, count), turns: turns.slice(0, turn), practice: unsaved }
    keep(exercise, again)
    setGame(again)
    show(count)
    setOver(null)
    setError('')
  }

  const turn = turns[turnAt(at)]
  const arrows: BoardArrow[] = []
  const mineToMove = at % 2 === 0 && at < moves.length
  if (over && mineToMove && turn?.best && turn.best !== moves[at]) {
    arrows.push({ uci: turn.best, color: 'best' })
  }

  const player = (who: Color) => (
    <div className="player">
      <span>{who === color ? (exercise[who] ?? 'You') : 'Stockfish'}</span>
      {who === side && (
        <button type="button" className="icon" onClick={flip} title="Flip board (F)" aria-label="Flip board">
          <FlipVertical2 size={18} />
        </button>
      )}
    </div>
  )

  const worst = over ? worstTurn(turns, color) : null
  const worstIndex = worst === null ? 0 : 2 * (worst - 1)
  const nextName = training ? 'Finish' : 'Next position'
  const next = (main: boolean) =>
    training ? (
      <a className={main ? 'go' : 'wide'} href="#/train">{nextName}</a>
    ) : (
      <button type="button" className={main ? 'go' : 'wide'} onClick={onNext}>{nextName}</button>
    )

  return (
    <main className="review">
      <section className="board-side">
        {player(side === 'white' ? 'black' : 'white')}
        <EvalBar value={turn?.eval ?? null} orientation={side} hidden={!over} />
        <Board
          fen={position?.fen ?? exercise.fen_before}
          lastMove={position?.uci ?? exercise.last_move}
          label={over && at % 2 === 1 ? turn.label : null}
          orientation={side}
          arrows={arrows}
          animate={animate}
          locked={busy || unanswered || !!over}
          onMove={(uci) => send([...moves, uci])}
        />
        {player(side)}
      </section>
      <aside className="panel">
        {training && <SessionBar>{over ? 'Done for today' : 'One position for today'}</SessionBar>}
        <div className="answered">
          <div className="verdict">
            {over ? (
              <div role="status">
                <h1 className={over.converted ? 'solved' : undefined}>
                  {over.converted && <Check size={20} aria-hidden="true" />}
                  {RESULTS[over.ended].title}
                </h1>
                <p className="muted">{RESULTS[over.ended].note}</p>
                {worst !== null ? (
                  <p className="slip">
                    <button type="button" className="line-move" onClick={() => goTo(worstIndex + 1)}>
                      {named({ ply: exercise.ply + worstIndex, san: line[worstIndex].san })}
                    </button>{' '}
                    gave away the most. {whatItDid(turns, worst, color)}{' '}
                    {turns[worst - 1].best && turns[worst - 1].best !== moves[worstIndex] && (
                      <>
                        Stockfish preferred{' '}
                        {describeLine(
                          worstIndex ? line[worstIndex - 1].fen : exercise.fen_before,
                          [turns[worst - 1].best!],
                        )[0].san}
                        .
                      </>
                    )}
                  </p>
                ) : (
                  !over.converted && (
                    <p className="slip">
                      {winFor(color, turns.at(-1)!.eval) >= 75
                        ? 'You were still winning.'
                        : 'No single move lost it. It slipped away little by little.'}
                    </p>
                  )
                )}
                <p className="more">
                  {!over.converted && worst !== null && worst > 1 && (
                    <button type="button" onClick={() => retryFrom(1, false)}>
                      Start over
                    </button>
                  )}
                  <a href={`#/games/${exercise.game_id}/${exercise.ply - 1}`}>See the full game</a>
                </p>
              </div>
            ) : (
              <>
                <h1>Win this position</h1>
                <p className="muted">
                  {story(exercise)} You have {color === 'white' ? 'White' : 'Black'} against
                  Stockfish.
                </p>
                {moves.length === 0 && (
                  <dl className="facts">
                    <dt>Game</dt>
                    <dd>
                      {exercise.time_class ?? 'Unknown type'},{' '}
                      {shortDate(exercise.date_played).replace('Today', 'today')}
                    </dd>
                    <dt>Time you had left</dt>
                    <dd>{clockText(exercise.time_left)}</dd>
                  </dl>
                )}
              </>
            )}
          </div>
          <Moves
            line={line}
            ply={exercise.ply}
            at={at}
            onGo={over ? goTo : null}
            labelOf={(index) => (over && index % 2 === 0 ? turns[index / 2 + 1]?.label : null)}
          />
        </div>
        {(error || pageError) && (
          <p className="error" role="alert">{error || pageError}</p>
        )}
        {busy && <p className="comes-back loading" role="status">Stockfish is thinking</p>}
        {over && comesBack && (
          <p className="comes-back">This position comes back {daysAway(comesBack)}.</p>
        )}
        <div className={busy || (over && comesBack) ? 'nav' : 'nav at-end'}>
          {!over ? (
            <>
              {moves.length === 0 ? (
                <button type="button" className="wide" onClick={onSkip}>
                  Skip this one
                </button>
              ) : (
                <button type="button" className="wide" onClick={giveUp} disabled={busy}>
                  Resign
                </button>
              )}
              {unanswered && (
                <button type="button" className="go" onClick={() => send(moves)} autoFocus>
                  Send again
                </button>
              )}
            </>
          ) : over.converted ? (
            next(true)
          ) : (
            <>
              {next(false)}
              <button
                type="button"
                className="go"
                // From the very start it's just a new try.
                onClick={() => (worst !== null && worst > 1 ? retryFrom(worst, true) : retryFrom(1, false))}
              >
                {worst !== null && worst > 1 ? 'Try again from there' : 'Start over'}
              </button>
            </>
          )}
        </div>
      </aside>
    </main>
  )
}
