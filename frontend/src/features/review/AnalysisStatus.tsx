import { savedEval } from '../../lib/evals'
import type { ReviewGame } from './api'
import { analysisText } from './words'

/** One line above the eval graph while the game isn't fully analyzed. */
export function AnalysisStatus({ game }: { game: ReviewGame }) {
  const text = analysisText(game)
  if (!text) return null
  const { moves, status, analyzing } = game
  const done = moves.filter((move) => savedEval(moves, move.ply)).length
  return (
    <p className={analyzing ? 'analysis-status now' : 'analysis-status'}>
      <small role="status">{text}</small>
      {status === 'pending' && (analyzing || done > 0) && (
        <small>
          {done} of {moves.length} moves
        </small>
      )}
    </p>
  )
}
