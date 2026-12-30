import { useCallback, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { Check, FlipVertical2 } from 'lucide-react'
import type { Color } from '../../api'
import { Board } from '../../components/Board'
import { EvalBar } from '../../components/EvalBar'
import { HeaderNote } from '../../components/HeaderNote'
import { named } from '../../lib/choices'
import { daysAway, messageOf, shortDate } from '../../lib/format'
import { describeLine } from '../../lib/tree'
import { START } from '../../lib/walk'
import { saveTry } from './api'
import type { Run } from './api'
import { againFor, roundsOf, startOf } from './rounds'
import type { RoundAsk } from './rounds'

const STEP_MS = 250
/** After my own move, so the reply doesn't come before I let go of the mouse. */
const REPLY_MS = 450

/** A move that counted, and how it went. */
export interface Result {
  ask: RoundAsk
  run: Run
  right: boolean
}

interface Props {
  runs: Run[]
  /** The top of the panel, given how many moves are done. */
  top: (done: number) => ReactNode
  onEnd: (results: Result[]) => void
}

/** Plays through the lines and stops at each move to ask. */
export function Drilling({ runs, top, onEnd }: Props) {
  const [queue, setQueue] = useState(() => roundsOf(runs))
  const [place, setPlace] = useState(0)
  const [at, setAt] = useState(() => startOf(queue[0], []))
  /** What I played instead, or '' if I asked to see it. Null while there is no answer. */
  const [wrong, setWrong] = useState<string | null>(null)
  const [missed, setMissed] = useState<string[]>([]) // in this round
  const [right, setRight] = useState<RoundAsk | null>(null) // the last one
  const [due, setDue] = useState<Record<string, string>>({}) // by position
  const [results, setResults] = useState<Result[]>([])
  const [flipped, setFlipped] = useState(false)
  const [error, setError] = useState('')
  /** Answers on their way to the server, and the ones that didn't get there. */
  const saving = useRef<Promise<unknown>>(Promise.resolve())
  const unsaved = useRef<[RoundAsk, string | null][]>([])

  const round = queue[place]
  const steps = describeLine(START, round.moves.slice(0, at))
  const fen = steps.at(-1)?.fen ?? START
  const ask = round.asks.find(({ ply }) => ply >= at)
  const here = ask?.ply === at
  const showing = here && (ask.show || wrong !== null)
  const asking = here && !showing
  const total = runs.reduce((sum, run) => sum + run.asks.length, 0)

  function save(answered: RoundAsk, played: string | null) {
    const sent = saveTry(answered, played).then(
      ({ next_due }) => setDue((old) => ({ ...old, [answered.position]: next_due })),
      (problem) => {
        unsaved.current.push([answered, played])
        setError(messageOf(problem))
      },
    )
    saving.current = Promise.all([saving.current, sent])
  }

  function saveAgain() {
    setError('')
    for (const [answered, played] of unsaved.current.splice(0)) save(answered, played)
  }

  /** `played` is null for "Show move". */
  function answer(played: string | null) {
    if (!ask || !here) return
    const isRight = played === ask.move
    if (asking) {
      if (ask.counts) {
        save(ask, played)
        setResults((old) => [...old, { ask, run: round, right: isRight }])
      }
      if (!isRight) {
        setWrong(played ?? '')
        setMissed((old) => [...old, ask.position])
        setRight(null)
        return
      }
      setRight(ask)
    } else if (!isRight) {
      return // the board waits for the move it shows
    } else {
      setRight(null)
    }
    setWrong(null)
    setAt(at + 1)
  }

  const next = useCallback(async () => {
    const again = againFor(round, missed)
    const rounds = again ? [...queue, again] : queue
    if (place + 1 === rounds.length) {
      await saving.current // what comes next depends on them
      onEnd(results)
      return
    }
    setQueue(rounds)
    setPlace(place + 1)
    setAt(startOf(rounds[place + 1], round.moves))
    setMissed([])
    setRight(null)
  }, [round, missed, queue, place, results, onEnd])

  // The moves between the questions play by themselves.
  const goal = ask && !here ? ask.ply : null
  useEffect(() => {
    if (goal === null) return
    const calm = matchMedia('(prefers-reduced-motion: reduce)').matches
    const timer = setTimeout(
      () => setAt(calm ? goal : at + 1),
      calm ? 0 : right?.ply === at - 1 ? REPLY_MS : STEP_MS,
    )
    return () => clearTimeout(timer)
  }, [goal, at, right])

  const goOn = () => {
    if (showing) answer(ask.move)
    else if (goal !== null) setAt(goal)
    else if (!ask) next()
  }

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.ctrlKey || event.metaKey || event.altKey) return
      const target = event.target as HTMLElement
      if (target.closest('select')) return
      const key = event.key.toLowerCase()
      if (key === 'f') setFlipped((now) => !now)
      // A click on the board takes the focus off "Next", so Enter has to work without it.
      else if (key === 'n' || (key === 'enter' && !target.closest('button, a'))) goOn()
      else return
      event.preventDefault()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  function verdict() {
    if (showing) return <Shown ask={ask} fen={fen} wrong={wrong} />
    if (asking) {
      return (
        <>
          <h1>What do you play here?</h1>
          {right ? (
            <p className="muted">{right.san} was right.{comesBack(due[right.position])}</p>
          ) : (
            !ask.counts && <p className="muted">You missed this one before.</p>
          )}
        </>
      )
    }
    if (ask) return right ? <Right ask={right} /> : <h1>You're {name(round.color)}</h1>
    if (missed.length) {
      return (
        <>
          <h1>End of this line</h1>
          <p className="muted">The {missed.length === 1 ? 'move' : 'moves'} you missed will come up again in a moment.</p>
        </>
      )
    }
    if (right) {
      return (
        <>
          <Right ask={right} />
          <p className="muted">{comesBack(due[right.position])}</p>
        </>
      )
    }
    return (
      <>
        <h1>That's the line</h1>
        <p className="muted">Now play your moves yourself.</p>
      </>
    )
  }

  const side = (round.color === 'white') === flipped ? 'black' : 'white'
  const strip = (color: Color) => (
    <div className="player">
      <span>{color === round.color ? 'You' : 'Your opponents'}</span>
      {color === side && ( // always at the bottom, whichever way the board faces
        <button type="button" className="icon" onClick={() => setFlipped(!flipped)} title="Flip board (F)" aria-label="Flip board">
          <FlipVertical2 size={18} />
        </button>
      )}
    </div>
  )

  return (
    <main className="review">
      <HeaderNote>{total - results.length} left</HeaderNote>
      <section className="board-side">
        {strip(side === 'white' ? 'black' : 'white')}
        <EvalBar value={null} orientation={side} hidden />
        <Board
          fen={fen}
          lastMove={steps.at(-1)?.uci ?? ''}
          label={null}
          orientation={side}
          arrows={showing ? [{ uci: ask.move, color: 'primary' }] : []}
          animate
          locked={!here}
          onMove={answer}
        />
        {strip(side)}
      </section>
      <aside className="panel drills">
        {top(results.length)}
        <div className="verdict" role="status">{verdict()}</div>
        <section>
          <h2>{round.name ?? 'Unnamed opening'}</h2>
          <p className="muted">
            {steps.length
              ? steps.map(({ san }, index) => (index % 2 ? san : named({ ply: index + 1, san }))).join(' ')
              : 'From the first move'}
          </p>
        </section>
        {error && (
          <div role="alert">
            <p className="error">{error}</p>
            <button type="button" onClick={saveAgain}>Save again</button>
          </div>
        )}
        <div className="nav at-end">
          {showing || !ask ? (
            <button
              key={`${place} ${at}`} // a new one, so it gets the focus again
              type="button"
              className="go"
              onClick={goOn}
              title="Next (N)"
              autoFocus
            >
              Next
            </button>
          ) : (
            <button
              type="button"
              className="wide"
              onClick={() => answer(null)}
              disabled={!asking}
              title="Counts as a miss"
            >
              Show move
            </button>
          )}
        </div>
      </aside>
    </main>
  )
}

const name = (color: Color) => (color === 'white' ? 'White' : 'Black')

const comesBack = (day?: string) => (day ? ` It comes back ${daysAway(day)}.` : '')

function Right({ ask }: { ask: RoundAsk }) {
  return (
    <h1 className="solved">
      <Check size={20} aria-hidden="true" /> {ask.san} is right
    </h1>
  )
}

/** The saved move, for a new one or after a miss. */
function Shown({ ask, fen, wrong }: { ask: RoundAsk; fen: string; wrong: string | null }) {
  const played = wrong ? (describeLine(fen, [wrong])[0]?.san ?? '') : ''
  const move = named({ ply: ask.ply + 1, san: ask.san })
  let title = `Your move is ${move}`
  if (wrong === null) title = `New: ${move}`
  else if (wrong && ask.good.includes(wrong)) title = `Good move, but yours is ${ask.san}`
  return (
    <>
      <h1>{title}</h1>
      {played && !ask.good.includes(wrong!) && <p>You played {played}.</p>}
      <p className="muted">Play {ask.san} on the board to go on. You'll be asked for it in a moment.</p>
      {ask.slip && (
        <p className="muted slip">
          In your last game that got here ({shortDate(ask.slip.at).replace('Today', 'today')}) you
          played {ask.slip.san}. <a href={`#/games/${ask.slip.id}/${ask.slip.ply}`}>See that game</a>
        </p>
      )}
    </>
  )
}
