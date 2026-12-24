import { count } from '../insights/numbers'
import type { Week } from './api'
import { dayName } from './scale'

/** How many days of each week had practice. */
export function WeekBars({ weeks }: { weeks: Week[] }) {
  return (
    <div>
      <h3>Days with practice, by week</h3>
      <ol
        className="week-bars"
        role="img"
        aria-label={weeks
          .map(({ start, days }) => `Week of ${dayName(start)}: ${count(days, 'day')}`)
          .join(', ')}
      >
        {weeks.map(({ start, days }, index) => (
          <li key={start}>
            <b>{days}</b>
            <i style={{ height: `${(96 * days) / 7}px` }} />
            <small>{(index === 0 || index === weeks.length - 1) && dayName(start)}</small>
          </li>
        ))}
      </ol>
    </div>
  )
}
