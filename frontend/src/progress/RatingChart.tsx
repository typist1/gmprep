import { useChartFocus } from '../insights/useChartFocus'
import type { Rating } from './api'
import { dayName, dayNumber, ticks } from './scale'

/** The rating at the end of each day with games. */
export function RatingChart({ rating: { days } }: { rating: Rating }) {
  const { active, setActive, chart } = useChartFocus(days.length)
  const start = dayNumber(days[0].day)
  const length = dayNumber(days[days.length - 1].day) - start
  const values = days.map(({ rating }) => rating)
  const marks = ticks(Math.min(...values), Math.max(...values))
  const [low, top] = [marks[0], marks[marks.length - 1]]
  const x = (day: string) => (100 * (dayNumber(day) - start)) / length
  const y = (rating: number) => (100 * (top - rating)) / (top - low)
  const last = days[days.length - 1]
  const at = active === null ? null : days[active]
  const middle = days.reduce((best, each) =>
    Math.abs(x(each.day) - 50) < Math.abs(x(best.day) - 50) ? each : best,
  )
  const dates = [days[0], ...(Math.abs(x(middle.day) - 50) < 20 ? [middle] : []), last]

  function follow(event: React.MouseEvent) {
    const box = event.currentTarget.getBoundingClientRect()
    const here = (100 * (event.clientX - box.left)) / box.width
    let nearest = 0
    days.forEach((each, index) => {
      if (Math.abs(x(each.day) - here) < Math.abs(x(days[nearest].day) - here)) nearest = index
    })
    setActive(nearest)
  }

  return (
    <div>
      <h3>Rating at the end of each day you played</h3>
      <div
        className="trend-plot"
        role="img"
        aria-label={`Rating by day, from ${days[0].rating} on ${dayName(days[0].day)} to ${last.rating} on ${dayName(last.day)}`}
        onMouseMove={follow}
        {...chart}
      >
        {marks.map((mark) => (
          <span key={mark} className="tick-y" style={{ top: `${y(mark)}%` }}>{mark}</span>
        ))}
        {dates.map(({ day }) => (
          <span
            key={day}
            className="tick-x"
            style={{ left: `${x(day)}%`, translate: `${-x(day)}%` }} // the ends stay inside
          >
            {dayName(day)}
          </span>
        ))}
        <svg viewBox="0 0 100 100" preserveAspectRatio="none">
          {marks.map((mark) => (
            <line key={mark} className="grid" x1="0" x2="100" y1={y(mark)} y2={y(mark)} />
          ))}
          {at && <line className="cross" x1={x(at.day)} x2={x(at.day)} y1="0" y2="100" />}
          <polyline points={days.map(({ day, rating }) => `${x(day)},${y(rating)}`).join(' ')} />
        </svg>
        {at && (
          <div className="tip" style={{ left: `${Math.max(16, Math.min(84, x(at.day)))}%` }}>
            {dayName(at.day)}: {at.rating}
          </div>
        )}
      </div>
    </div>
  )
}
