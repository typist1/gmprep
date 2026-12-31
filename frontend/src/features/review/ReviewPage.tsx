import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Check, ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight, Cpu, ExternalLink, FlipVertical2,
} from 'lucide-react'
import type { Color } from '../../api'
import { Board } from '../../components/Board'
import type { BoardArrow } from '../../components/Board'
import { EvalBar } from '../../components/EvalBar'
import { SessionBar } from '../../components/SessionBar'
import { clockAt, clockText, finishedReview, mistakePlies, savedEval } from '../../lib/evals'
import { messageOf } from '../../lib/format'
import { IN_SESSION, inSession } from '../../lib/session'
import { buildTree, endOfLine, gamePly, movesTo, playLine } from '../../lib/tree'
import { useLiveEval } from '../../lib/useLiveEval'
import { isEmpty } from '../notes/notebook'
import { useNotes } from '../notes/useNotes'
import { getGame, markReviewed, prioritizeGame, tryMove } from './api'
import type { ReviewGame } from './api'
import { AnalysisStatus } from './AnalysisStatus'
import { EvalGraph } from './EvalGraph'
import { MoveList } from './MoveList'
import { MovePanel } from './MovePanel'
import type { Challenge } from './MovePanel'
import './review.css'

const POLL_MS = 3000
const SLIDE_MS = 150

/** Loads the game, and keeps loading it while the worker is still busy with it. */
export function ReviewPage({ id, onReviewed }: { id: number; onReviewed: () => void }) {
  const [game, setGame] = useState<ReviewGame | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let timer: number | undefined
    let stopped = false
    let asked = false

    async function load() {
      let unfinished = true
      try {
        const latest = await getGame(id)
        if (stopped) return
        setGame(latest)
        setError('')
        unfinished = latest.status === 'pending' || latest.status === 'first'
        if (unfinished && !asked) {
          asked = true
          prioritizeGame(id).catch(() => {}) // only affects the order of work
        }
      } catch (problem) {
        if (stopped) return
        setError(messageOf(problem))
      }
      if (unfinished && !stopped) timer = window.setTimeout(load, POLL_MS)
    }

    load()
    return () => {
      stopped = true
      window.clearTimeout(timer)
    }
  }, [id])

  if (game) return <Review game={game} onReviewed={onReviewed} />
  if (error) {
    return (
      <main className="page">
        <h1>Can't open this game</h1>
        <p className="error">{error}</p>
        <p>
          <a href="#/">Back to your games</a>
        </p>
      </main>
    )
  }
  return (
    <main className="review loading" aria-busy="true" aria-label="Loading game">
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

function plyFromAddress(last: number): number {
  const ply = Number(location.hash.split('?')[0].split('/')[3])
  return Number.isInteger(ply) && ply > 0 ? Math.min(ply, last) : 0
}

function Review({ game, onReviewed }: { game: ReviewGame; onReviewed: () => void }) {
  const { moves } = game
  const [tree, setTree] = useState(() => buildTree(moves.map((move) => move.uci)))
  const [at, setAt] = useState(() => plyFromAddress(moves.length))
  const [side, setSide] = useState<Color>(game.color)
  const [engineOn, setEngineOn] = useState(false)
  const [revealed, setRevealed] = useState<ReadonlySet<number>>(new Set())
  const [animate, setAnimate] = useState(true)
  const [challenge, setChallenge] = useState<Challenge | null>(null)
  const [reviewed, setReviewed] = useState(game.reviewed)
  const notes = useNotes(game.id)
  const [training] = useState(() => inSession(location.hash))
  const autoMark = useRef(!game.reviewed) // once per visit, so unmarking it sticks
  const lastStep = useRef(0)
  const visit = useRef(0) // changes on every step, so late answers can be dropped

  const node = tree[at]
  const ply = gamePly(tree, at)
  const move = node.inGame && at > 0 ? moves[at - 1] : null

  const go = useCallback((id: number) => {
    const now = performance.now()
    const calm = !matchMedia('(prefers-reduced-motion: reduce)').matches
    setAnimate(calm && now - lastStep.current > SLIDE_MS)
    lastStep.current = now
    visit.current++
    setChallenge(null)
    setAt(id)
  }, [])

  function play(from: number, uciMoves: string[]) {
    const [next, id] = playLine(tree, from, uciMoves)
    setTree(next)
    go(id)
  }

  /** Goes to a move. One of the user's own mistakes opens as a challenge, on the
   * position before it, until its answer has been seen. */
  const open = useCallback(
    (target: number) => {
      const mistake = target > 0 && target <= moves.length ? moves[target - 1] : null
      if (mistake?.top_moves && mistake.label !== 'good' && !revealed.has(target)) {
        go(target - 1)
        setChallenge({ ply: target, tried: null, solved: false, error: '' })
      } else {
        go(target)
      }
    },
    [go, moves, revealed],
  )

  function reveal(target: number) {
    setRevealed(new Set([...revealed, target]))
    go(target)
  }

  async function attempt({ ply: target }: Challenge, uci: string) {
    const [next, id] = playLine(tree, target - 1, [uci])
    const { san, fen } = next[id]
    const waiting: Challenge = {
      ply: target,
      tried: { san, uci, fen, judgement: null },
      solved: false,
      error: '',
    }
    const started = ++visit.current
    setAnimate(true)
    setChallenge(waiting)
    try {
      const judgement = await tryMove(game.id, target, uci)
      if (visit.current !== started) return
      if (judgement.correct) {
        // A good move joins the tree, so the user can play on from it.
        setTree(next)
        setAt(id)
        setRevealed((now) => new Set([...now, target]))
      }
      setChallenge({
        ...waiting,
        tried: { san, uci, fen, judgement },
        solved: judgement.correct,
      })
    } catch (problem) {
      if (visit.current !== started) return
      setChallenge({ ply: target, tried: null, solved: false, error: messageOf(problem) })
    }
  }

  const mistakes = mistakePlies(moves, game.color)
  const here = challenge?.ply ?? ply
  const nextMistake = mistakes.find((candidate) => candidate > here) ?? 0
  const previousMistake = mistakes.findLast((candidate) => candidate < here) ?? 0

  useEffect(() => {
    history.replaceState(null, '', `#/games/${game.id}${ply ? `/${ply}` : ''}${training ? IN_SESSION : ''}`)
  }, [game.id, ply, training])

  const mark = useCallback(
    (value: boolean) => {
      autoMark.current = false
      setReviewed(value)
      markReviewed(game.id, value).then(onReviewed, () => setReviewed(!value))
    },
    [game.id, onReviewed],
  )

  // Only after a step, so reopening a game at its last move doesn't count.
  const finished =
    game.status !== 'pending' &&
    finishedReview(moves, game.color, node.inGame && !challenge ? at : 0, revealed)
  useEffect(() => {
    if (finished && autoMark.current && visit.current > 0) mark(true)
  }, [finished, mark])

  const back = node.parent ?? at
  const forward = node.children[0] ?? at
  const last = endOfLine(tree, at)

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.ctrlKey || event.metaKey || event.altKey) return
      if ((event.target as HTMLElement).closest('input, textarea, select, dialog')) return
      const actions: Record<string, () => void> = {
        ArrowLeft: () => go(back),
        ArrowRight: () => go(forward),
        Home: () => go(0),
        End: () => go(last),
        f: () => setSide((now) => (now === 'white' ? 'black' : 'white')),
        n: () => nextMistake && open(nextMistake),
      }
      const action = actions[event.key.length === 1 ? event.key.toLowerCase() : event.key]
      if (!action) return
      event.preventDefault()
      action()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [go, open, back, forward, last, nextMistake])

  // Stockfish stays quiet during a challenge, or it would give the answer away.
  const useLive = !challenge && (engineOn || !node.inGame)
  const live = useLiveEval(movesTo(tree, at), useLive)

  // Live results win. Otherwise use what the worker saved for this game position.
  const judged = challenge?.tried?.judgement
  const value = judged ?? live.result ?? (node.inGame ? savedEval(moves, at) : null)

  const showAnswer = !!move && revealed.has(move.ply)
  const myMistake = !!move && move.color === game.color && !!move.label && move.label !== 'good'
  const arrows: BoardArrow[] = []
  if (challenge) {
    // The board says enough: the tried move, and what it runs into.
    if (judged && !judged.correct && judged.reply.length) {
      arrows.push({ uci: judged.reply[0], color: 'blunder' })
    }
  } else if (useLive) {
    if (live.result?.lines.length) arrows.push({ uci: live.result.lines[0].move, color: 'best' })
  } else if (move && myMistake) {
    // Hidden until asked for. The text in the panel follows the same rule.
    if (showAnswer && move.top_moves) {
      arrows.push({ uci: move.top_moves[0].move, color: 'best' })
      if (move.punishing_line?.length) {
        arrows.push({ uci: move.punishing_line[0], color: 'blunder' })
      }
    }
  } else if (move?.label && move.best_move && move.best_move !== move.uci) {
    arrows.push({ uci: move.best_move, color: 'best' })
  }

  // A wrong try is only shown on the board. It never joins the tree.
  const tried = challenge && !challenge.solved ? challenge.tried : null
  const shown = tried
    ? { fen: tried.fen, uci: tried.uci, label: tried.judgement?.label ?? null }
    : { fen: node.fen, uci: node.uci, label: move && !challenge ? move.label : null }

  const other: Color = side === 'white' ? 'black' : 'white'
  const flip = () => setSide(other)

  function player(color: Color) {
    const clock = clockAt(moves, ply, color, game.base_time)
    const rating = color === 'white' ? game.white_rating : game.black_rating
    return (
      <div className="player">
        <span>{game[color] ?? 'Unknown'}</span>
        <small>{rating ?? 'No rating'}</small>
        {color === side && ( // always at the bottom, whichever way the board faces
          <>
            <button type="button" className="icon" onClick={flip} title="Flip board (F)" aria-label="Flip board">
              <FlipVertical2 size={18} />
            </button>
            <button
              type="button"
              className="icon"
              onClick={() => setEngineOn(!engineOn)}
              aria-pressed={engineOn}
              title={engineOn ? 'Turn off live Stockfish' : 'Turn on live Stockfish'}
              aria-label="Live Stockfish"
            >
              <Cpu size={18} />
            </button>
            <button
              type="button"
              className="icon"
              onClick={() => mark(!reviewed)}
              aria-pressed={reviewed}
              title={reviewed ? 'Reviewed. Click to unmark' : 'Mark as reviewed'}
              aria-label="Reviewed"
            >
              <Check size={18} />
            </button>
            {game.url && (
              <a className="icon" href={game.url} target="_blank" rel="noreferrer" title="Open the original game" aria-label="Open the original game">
                <ExternalLink size={18} />
              </a>
            )}
          </>
        )}
        <time className={clock === null ? 'unknown' : undefined}>{clockText(clock)}</time>
      </div>
    )
  }

  return (
    <main className="review">
      <section className="board-side">
        {player(other)}
        <EvalBar value={value} orientation={side} />
        <Board
          fen={shown.fen}
          lastMove={shown.uci}
          label={shown.label}
          locked={!!challenge?.tried && !challenge.solved}
          orientation={side}
          arrows={arrows}
          animate={animate}
          onMove={(uci) =>
            challenge && !challenge.solved ? attempt(challenge, uci) : play(at, [uci])
          }
        />
        {player(side)}
      </section>
      <aside className="panel">
        {training && (
          <SessionBar>{reviewed ? 'Game reviewed' : 'Look at each of your mistakes'}</SessionBar>
        )}
        <MovePanel
          game={game}
          tree={tree}
          at={at}
          orientation={side}
          live={useLive ? live : null}
          challenge={challenge}
          revealed={showAnswer}
          notes={notes}
          onReveal={reveal}
          onChallenge={open}
          onRetry={() => challenge && open(challenge.ply)}
          onPlay={play}
          onGo={go}
        />
        <MoveList
          tree={tree}
          moves={moves}
          at={challenge && !challenge.solved ? challenge.ply : at}
          noted={(ply) => !isEmpty(notes.notes[ply])}
          onGo={(id) => (tree[id].inGame ? open(id) : go(id))}
        />
        <AnalysisStatus game={game} />
        <EvalGraph game={game} ply={here} onJump={open} />
        <div className="nav">
          <button type="button" onClick={() => go(0)} disabled={at === 0} title="First (Home)" aria-label="First move">
            <ChevronsLeft size={18} />
          </button>
          <button type="button" onClick={() => go(back)} disabled={at === 0} title="Back (left arrow)" aria-label="Back">
            <ChevronLeft size={18} />
          </button>
          <button type="button" onClick={() => go(forward)} disabled={forward === at} title="Next (right arrow)" aria-label="Next move">
            <ChevronRight size={18} />
          </button>
          <button type="button" onClick={() => go(last)} disabled={last === at} title="Last (End)" aria-label="Last move">
            <ChevronsRight size={18} />
          </button>
          {node.inGame || challenge ? (
            nextMistake || !previousMistake ? (
              <button type="button" className={tried ? 'go quiet' : 'go'} onClick={() => open(nextMistake)} disabled={!nextMistake} title="Next mistake (N)">
                Next mistake
              </button>
            ) : (
              <button type="button" className={tried ? 'go quiet' : 'go'} onClick={() => open(previousMistake)}>
                Previous mistake
              </button>
            )
          ) : (
            <button type="button" className="go" onClick={() => go(ply)}>
              Back to the game
            </button>
          )}
        </div>
      </aside>
    </main>
  )
}
