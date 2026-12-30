import type { Waiting } from './waiting'
import { count } from './words'

type Running = Extract<Waiting, { step: 'fetching' | 'checking' }>

/** How far it is with one player, and that I can leave meanwhile. */
export function Progress({ waiting, stuck }: { waiting: Running; stuck: boolean }) {
  const { step, name } = waiting
  const fetching = step === 'fetching'
  const label = fetching
    ? `Getting ${name}'s games: ${waiting.fetching.games} so far`
    : `Checking ${name}'s openings: ${waiting.opponent.checked} of ${count(waiting.opponent.games, 'game')}`
  const value = fetching ? waiting.fetching.part : waiting.opponent.checked / waiting.opponent.games
  const paused = !fetching && stuck
  return (
    <div className="prep-progress">
      <p>
        {label}
        <small>Step {fetching ? 1 : 2} of 2</small>
      </p>
      <progress value={value} aria-label={label} />
      {fetching && waiting.fetching.message && <p className="hint">{waiting.fetching.message}</p>}
      {paused && (
        <p className="hint">
          Paused. Start the worker again in <code>backend/</code> with{' '}
          <code>.venv/bin/python -m app.worker</code>
        </p>
      )}
      {!paused && (
        <p className="hint">
          {!fetching && 'Stockfish looks for moves you can punish. What it finds shows up as it goes. '}
          You can use the rest of gmPrep meanwhile. A note tells you when it's ready.
        </p>
      )}
    </div>
  )
}
