import { useState } from 'react'
import { Check, FlipVertical2 } from 'lucide-react'
import type { Color } from '../../api'
import { daysAway, messageOf } from '../../lib/format'
import { Moves } from '../playout/Moves'
import { useSteps } from '../playout/useSteps'
import { Board } from '../../components/Board'
import type { BoardArrow } from '../../components/Board'
import { EvalBar } from '../../components/EvalBar'
import { clockText } from '../../lib/evals'
import { describeLine } from '../../lib/tree'
import { SessionBar } from '../../components/SessionBar'
import { sendMove, showMoves } from './api'
import type { Answer, Endgame, Shown } from './api'
import { alsoRight, isKnown, keeps, titleOf, whatWentWrong, whyOver } from './words'

interface Props {
  endgame: Endgame
  /** How far today's session is, if it was opened from there. */
  session: { done: number; total: number } | null
  /** Where the button at the end leads, and what it says. */
  next: { to: string; name: string }
  /** A try was saved, so what comes next can be different. */
  onSaved: () => void
}

/** One endgame, played until it's decided. A move that gives the result away is taken back. */
export function Playing({ endgame, session, next, onSaved }: Props) {
  const { key, goal, color, fen, ply } = endgame
  const [moves, setMoves] = useState<string[]>([])
  /** About my last move. */
  const [answer, setAnswer] = useState<Answer | null>(null)
  const [shown, setShown] = useState<Shown | null>(null)
  const [missed, setMissed] = useState(false)
  const [comesBack, setComesBack] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const wrong = answer?.kept === false
  const over = !!answer?.ended && !wrong
  const { at, show, goTo, animate, side, flip } = useSteps(moves.length, color, over)
  const line = describeLine(fen, moves)
  const board = at ? line[at - 1] : null
  /** There was no answer, so my move is still waiting. */
  const unanswered = !busy && !answer && moves.length % 2 === 1
  /** Before my wrong move, if there is one. */
  const before = wrong ? moves.slice(0, -1) : moves
  const beforeFen = before.length ? line[before.length - 1].fen : fen

  async function run(work: () => Promise<void>) {
    setError('')
    setBusy(true)
    try {
      await work()
    } catch (problem) {
      setError(messageOf(problem))
    } finally {
      setBusy(false)
    }
  }

  const saved = (due: string) => {
    setComesBack(due)
    onSaved()
  }

  const put = (played: string[]) => {
    setMoves(played)
    show(played.length)
  }

  const send = (played: string[]) => {
    put(played)
    setAnswer(null)
    setShown(null)
    run(async () => {
      const latest = await sendMove(key, played)
      setAnswer(latest)
      if (!latest.kept) setMissed(true)
      else if (latest.reply) put([...played, latest.reply])
      if (latest.next_due) saved(latest.next_due)
    })
  }

  const takeBack = () => {
    put(before)
    setAnswer(null)
    setError('')
  }

  const reveal = () =>
    run(async () => {
      const found = await showMoves(key, before)
      takeBack()
      setShown(found)
      setMissed(true)
      saved(found.next_due)
    })

  const arrows: BoardArrow[] = []
  if (wrong && answer.reply && answer.ended === 'slipped') {
    arrows.push({ uci: answer.reply, color: 'blunder' })
  }
  if (shown) arrows.push({ uci: shown.moves[0], color: 'best' })

  const sanOf = (from: string, uci: string) => describeLine(from, [uci])[0]?.san ?? uci

  function verdict() {
    if (over) {
      return (
        <>
          <h1 className="solved">
            <Check size={20} aria-hidden="true" />
            {goal === 'win' ? 'You won it' : 'You held the draw'}
          </h1>
          <p className="muted">
            {whyOver(answer.ended!, goal)}
            {missed && ' It took more than one try.'}
          </p>
          {answer.idea && <p className="idea">{answer.idea}</p>}
          {!isKnown(endgame) && (
            <p className="idea">
              <a href={`#/games/${endgame.game_id}/${ply - 1}`}>See the full game</a>
            </p>
          )}
        </>
      )
    }
    if (wrong) {
      const mine = line[line.length - 1]
      const reply = answer.reply ? sanOf(mine.fen, answer.reply) : ''
      const { title, note } = whatWentWrong(answer, goal, color, mine.san, reply)
      return (
        <>
          <h1>{title}</h1>
          <p className="muted">
            {note}
            {answer.original && " It's also what you played in the game."}
          </p>
        </>
      )
    }
    if (shown) {
      const sans = shown.moves.map((uci) => sanOf(beforeFen, uci))
      return (
        <>
          <h1>{keeps(sans[0], goal)}</h1>
          <p className="muted">{alsoRight(sans.slice(1))} Play on from here.</p>
          {shown.idea && <p className="idea">{shown.idea}</p>}
        </>
      )
    }
    if (unanswered) {
      return (
        <>
          <h1>Your move isn't checked yet</h1>
          <p className="error" role="alert">{error}</p>
        </>
      )
    }
    return (
      <>
        <h1>{goal === 'win' ? 'Win this endgame' : 'Hold the draw'}</h1>
        {answer ? (
          <p className="muted">{keeps(line[line.length - 2].san, goal)}.</p>
        ) : (
          <p className="muted">
            You have {color === 'white' ? 'White' : 'Black'}.{' '}
            {isKnown(endgame)
              ? "You'll see right away if a move gives the result away."
              : `You gave the ${goal} away here.`}
          </p>
        )}
        {moves.length === 0 && (
          <dl className="facts">
            <dt>{isKnown(endgame) ? 'Endgame' : 'Game'}</dt>
            <dd>{titleOf(endgame)}</dd>
            {!isKnown(endgame) && (
              <>
                <dt>Time you had left</dt>
                <dd>{clockText(endgame.time_left)}</dd>
              </>
            )}
          </dl>
        )}
      </>
    )
  }

  const player = (who: Color) => (
    <div className="player">
      <span>{who === color ? 'You' : 'Tablebase'}</span>
      {who === side && (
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
        <EvalBar value={null} orientation={side} hidden />
        <Board
          fen={board?.fen ?? fen}
          lastMove={board?.uci ?? (isKnown(endgame) ? '' : (endgame.last_move ?? ''))}
          label={wrong ? 'blunder' : null}
          orientation={side}
          arrows={arrows}
          animate={animate}
          locked={busy || unanswered || wrong || over}
          onMove={(uci) => send([...moves, uci])}
        />
        {player(side)}
      </section>
      <aside className="panel endgame">
        {session ? (
          <SessionBar>{session.done} of {session.total} endgames done</SessionBar>
        ) : (
          <div className="practicing">
            <a href="#/endgames">All endgames</a>
          </div>
        )}
        <div className="answered">
          <div className="verdict" role="status">{verdict()}</div>
          <Moves
            line={line}
            ply={ply}
            at={at}
            onGo={over ? goTo : null}
            labelOf={(index) => (wrong && index === moves.length - 1 ? 'blunder' : null)}
          />
        </div>
        {error && !unanswered && <p className="error" role="alert">{error}</p>}
        {busy && <p className="comes-back loading" role="status">Checking</p>}
        {!busy && comesBack && (over || wrong || shown) && (
          <p className="comes-back">This endgame comes back {daysAway(comesBack)}.</p>
        )}
        <div className={busy || (comesBack && (over || wrong || shown)) ? 'nav' : 'nav at-end'}>
          {over ? (
            <a className="go" href={next.to}>{next.name}</a>
          ) : (
            <>
              {!shown && !unanswered && (
                <button type="button" className="wide" onClick={reveal} disabled={busy} title={missed ? undefined : 'Counts as a miss'}>
                  Show move
                </button>
              )}
              {wrong && (
                <button type="button" className="go" onClick={takeBack} disabled={busy} autoFocus>
                  Try again
                </button>
              )}
              {unanswered && (
                <>
                  <button type="button" className="wide" onClick={takeBack}>Take it back</button>
                  <button type="button" className="go" onClick={() => send(moves)} autoFocus>
                    Send again
                  </button>
                </>
              )}
            </>
          )}
        </div>
      </aside>
    </main>
  )
}
