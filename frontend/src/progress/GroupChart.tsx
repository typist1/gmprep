import { useChartFocus } from '../insights/useChartFocus'
import type { Measure, Point } from './api'
import { daysText, dayName, per100, ticks } from './scale'

/** One dot per group of games, with how far luck alone could move it. */
export function GroupChart({ measure: { title, unit, points } }: { measure: Measure }) {
  const { active, setActive, chart } = useChartFocus(points.length)
  const marks = ticks(0, 100 * Math.max(...points.map(({ high }) => high)))
  const top = marks[marks.length - 1]
  const x = (index: number) => (100 * (index + 0.5)) / points.length
  const y = (rate: number) => 100 - (10000 * rate) / top
  const last = points.length - 1
  // With many groups only the ends are written out, and the rest are in the numbers below.
  const written = (index: number) => points.length <= 6 || index === 0 || index === last
  const describe = (point: Point) =>
    `${daysText(point)}: ${point.count.toLocaleString('en')} of ${point.of.toLocaleString('en')}`

  return (
    <div>
      <h3>In 100 {unit}, by the day each group ended</h3>
      <div
        className="trend-plot"
        role="img"
        aria-label={`${title}, in 100 ${unit}. ${points
          .map((point) => `${daysText(point)}: ${per100(point.rate)}`)
          .join(', ')}`}
        {...chart}
      >
        {marks.map((mark) => (
          <span key={mark} className="tick-y" style={{ top: `${y(mark / 100)}%` }}>{mark}</span>
        ))}
        <svg viewBox="0 0 100 100" preserveAspectRatio="none">
          {marks.map((mark) => (
            <line key={mark} className="grid" x1="0" x2="100" y1={y(mark / 100)} y2={y(mark / 100)} />
          ))}
          {points.map((point, index) => (
            <line
              key={point.from + index}
              className="reach"
              x1={x(index)}
              x2={x(index)}
              y1={y(point.low)}
              y2={y(point.high)}
            />
          ))}
        </svg>
        {points.map((point, index) => (
          <div
            key={point.from + index}
            className={active === index ? 'trend-point active' : 'trend-point'}
            style={{ left: `${x(index)}%`, width: `${100 / points.length}%` }}
            onMouseEnter={() => setActive(index)}
          >
            <i style={{ top: `${y(point.rate)}%` }} />
            {written(index) && <b style={{ top: `${y(point.high)}%` }}>{per100(point.rate)}</b>}
          </div>
        ))}
        {points.map(
          (point, index) =>
            (points.length <= 4 || index === 0 || index === last) && (
              <span key={point.from + index} className="tick-x" style={{ left: `${x(index)}%` }}>
                {dayName(point.to)}
              </span>
            ),
        )}
        {active !== null && (
          <div className="tip" style={{ left: `${Math.max(24, Math.min(76, x(active)))}%` }}>
            {describe(points[active])}
          </div>
        )}
      </div>
    </div>
  )
}
