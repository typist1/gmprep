import { useEffect, useState } from 'react'
import { moveNumber } from '../openings/walk'
import { getGameLeft } from './api'
import type { GameLeft } from './api'

/** Where a game left the user's lines. Never says what the saved move was, since that can
 * be the answer to one of the game's mistakes. */
export function GameNote({ id }: { id: number }) {
  const [found, setFound] = useState<GameLeft | null>(null)

  useEffect(() => {
    let current = true
    // Without it the review still works, so a failure shows nothing.
    getGameLeft(id).then((next) => current && setFound(next), () => {})
    return () => {
      current = false
    }
  }, [id])

  if (!found?.moves) return null
  const { left } = found
  if (!left) return <p className="muted">This game stayed in your repertoire.</p>
  const move = <a href={`#/games/${id}/${left.ply}`}>{`${moveNumber(left.ply)}${left.san}`}</a>
  return (
    <p className="muted">
      {left.by === 'me' && <>You left your repertoire with {move}.</>}
      {left.by === 'opponent' && <>Your opponent left your repertoire with {move}.</>}
      {left.by === 'end' && <>Your repertoire ends at {move}.</>}
    </p>
  )
}
