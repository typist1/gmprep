import { clockText } from '../../lib/evals'
import type { PacePoint } from './api'
import { clockTicks } from './numbers'
import { useChartFocus } from './useChartFocus'

const LINES = [
  { key: 'them', name: 'Your opponents' },
  { key: 'you', name: 'You' },
] as const

/** Time left by move number, for the user and their opponents. */
export function PaceChart({ points }: { points: PacePoint[] }) {
  const { active, setActive, chart } = useChartFocus(points.length)
  if (points.length < 2) return null
  const first = points[0].move
  const last = points[points.length - 1].move
  const most = Math.max(...points.flatMap((point) => [point.you, point.them]))
  const x = (move: number) => (100 * (move - first)) / (last - first)
  const y = (seconds: number) => 100 - (100 * seconds) / most
  const moveTicks = points.filter(({ move }) => move % 10 === 0)
  const at = active === null ? null : points[active]
  // The spot to read as an example, since the chart shows every move.
  const sample = points.find(({ move }) => move === 20) ?? points[points.length - 1]

  function follow(event: React.MouseEvent) {
    const box = event.currentTarget.getBoundingClientRect()
    const move = first + ((event.clientX - box.left) / box.width) * (last - first)
    let nearest = 0
    points.forEach((point, index) => {
      if (Math.abs(point.move - move) < Math.abs(points[nearest].move - move)) nearest = index
    })
    setActive(nearest)
  }

  return (
    <div className="pace">
      <h3>Usual time left after each move</h3>
      <ul>
        {LINES.map(({ key, name }) => (
          <li key={key}>
            <i className={key} />
            {name}
          </li>
        ))}
      </ul>
      <div
        className="pace-plot"
        role="img"
        aria-label={`Usual time left by move number. After move ${sample.move}, you have ${clockText(sample.you)} and your opponents ${clockText(sample.them)}.`}
        onMouseMove={follow}
        {...chart}
      >
        {clockTicks(most).map((seconds) => (
          <span key={seconds} className="tick-y" style={{ top: `${y(seconds)}%` }}>
            {clockText(seconds).replace('.0', '')}
          </span>
        ))}
        {moveTicks.map(({ move }) => (
          <span key={move} className="tick-x" style={{ left: `${x(move)}%` }}>
            {move}
          </span>
        ))}
        <svg viewBox="0 0 100 100" preserveAspectRatio="none">
          {clockTicks(most).map((seconds) => (
            <line key={seconds} className="grid" x1="0" x2="100" y1={y(seconds)} y2={y(seconds)} />
          ))}
          {at && <line className="cross" x1={x(at.move)} x2={x(at.move)} y1="0" y2="100" />}
          {LINES.map(({ key }) => (
            <polyline
              key={key}
              className={key}
              points={points.map((point) => `${x(point.move)},${y(point[key])}`).join(' ')}
            />
          ))}
        </svg>
        {at && (
          <div className="tip" style={{ left: `${Math.max(24, Math.min(76, x(at.move)))}%` }}>
            Move {at.move}: you {clockText(at.you)}, opponents {clockText(at.them)}
          </div>
        )}
      </div>
      <small className="axis-name">Move number</small>
    </div>
  )
}
