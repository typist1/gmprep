import type { Color } from '../api'
import { barText, evalText } from '../lib/evals'
import type { Eval } from '../lib/evals'

interface Props {
  value: Eval | null
  orientation: Color
  /** Keeps the space but shows nothing, for when an eval would be a hint. */
  hidden?: boolean
}

/** White's share of the bar, with the eval written in it. */
export function EvalBar({ value, orientation, hidden }: Props) {
  if (hidden) return <div className="eval-bar empty" aria-hidden="true" />
  const win = value?.win ?? 50
  const label = value ? `Eval ${evalText(value)}` : 'No eval yet'
  return (
    <div
      className={orientation === 'white' ? 'eval-bar' : 'eval-bar flipped'}
      role="img"
      aria-label={label}
      title={label}
    >
      <i style={{ height: `${win}%` }} />
      {/* White's part can be too thin to write in, so then it goes right next to it. */}
      {value && <span className={win < 4 ? 'outside' : undefined}>{barText(value)}</span>}
    </div>
  )
}
