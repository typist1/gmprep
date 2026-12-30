import { myPlies, named, sanOf } from '../../lib/choices'
import { positionOf } from '../../lib/walk'
import type { Walk } from '../openings/useWalk'
import { changesTo } from './changes'
import type { Saved } from './useSaved'
import './repertoire.css'

/** The user's saved move for the position on the board, or for the one just before it.
 * `main` makes saving the blue button of the page. */
export function MyMove({ walk, saved, main }: { walk: Walk; saved: Saved; main?: boolean }) {
  if (!saved.moves) return saved.error ? <p className="error" role="alert">{saved.error}</p> : null
  return (
    <section className="my-move">
      {walk.myTurn ? (
        <ToPlay walk={walk} moves={saved.moves} />
      ) : (
        walk.at > 0 && <JustPlayed walk={walk} saved={saved} moves={saved.moves} main={main} />
      )}
      <SavedNote saved={saved} />
    </section>
  )
}

interface PartProps {
  walk: Walk
  moves: NonNullable<Saved['moves']>
}

function ToPlay({ walk, moves }: PartProps) {
  const position = positionOf(walk.fen)
  const move = moves[position]
  if (!move) {
    return <p className="muted">You have no saved move here. Play one on the board to save it.</p>
  }
  return (
    <p>
      Your move here is{' '}
      <button type="button" className="line-move" onClick={() => walk.play([move])}>
        {named({ ply: walk.at + 1, san: sanOf(position, move) })}
      </button>
    </p>
  )
}

function JustPlayed({ walk, moves, saved, main }: PartProps & { saved: Saved; main?: boolean }) {
  const plies = myPlies(walk.steps.slice(0, walk.at), walk.color)
  const last = plies.at(-1)
  if (!last) return null // the opponent moves first
  const { changes, replaced } = changesTo(plies, moves)
  if (!changes.length) {
    return (
      <div className="my-move-row">
        <p>{named(last)} is your move here.</p>
        <button type="button" onClick={() => saved.remove(last.position)}>Remove</button>
      </div>
    )
  }
  const now = replaced.find(({ ply }) => ply === last.ply)
  const earlier = replaced.filter(({ ply }) => ply !== last.ply)
  const isSaved = moves[last.position] === last.move
  let button = `Make ${named(last)} my move`
  if (now) button = `Change my move to ${named(last)}`
  else if (isSaved) button = 'Save this line'
  return (
    <>
      {now && <p>Your move here is {named({ ...last, san: now.old })}.</p>}
      {earlier.length > 0 && (
        <p className="muted">
          Your lines go another way before this. Saving also changes{' '}
          {earlier.map(({ ply, san, old }) => `${named({ ply, san: old })} to ${san}`).join(', ')}.
        </p>
      )}
      <button
        type="button"
        className={main ? 'go' : undefined}
        onClick={() => saved.save(changes, isSaved ? 'Saved this line.' : `Saved ${named(last)}.`)}
      >
        {button}
      </button>
    </>
  )
}

/** What the last change did, with a way back. */
export function SavedNote({ saved }: { saved: Saved }) {
  return (
    <>
      {saved.error && <p className="error" role="alert">{saved.error}</p>}
      {saved.note && (
        <p className="muted saved-note" role="status">
          {saved.note.text}{' '}
          {saved.note.undo.length > 0 && saved.note.text !== 'Undone.' && (
            <button type="button" className="line-move" onClick={saved.undo}>Undo</button>
          )}
        </p>
      )}
    </>
  )
}
