import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { messageOf } from '../../lib/format'
import { useLast } from '../../lib/useLast'
import { InsightsTabs } from '../insights/InsightsTabs'
import { count } from '../insights/numbers'
import { getProgress } from './api'
import type { Measure, Practice, Progress, Rating } from './api'
import { GroupChart } from './GroupChart'
import { RatingChart } from './RatingChart'
import { dayName, daysText, per100 } from './scale'
import { WeekBars } from './WeekBars'
import '../insights/insights.css'
import './progress.css'

const kindFrom = (hash: string) => new URLSearchParams(hash.split('?')[1]).get('kind') ?? ''

/** Whether the user's games change over time, and how much they practice. */
export function ProgressPage() {
  const [kind, setKind] = useState(() => kindFrom(location.hash))
  const [asked, setAsked] = useState(0)
  const [last, setLast] = useLast<{ asked: string; data: Progress }>(
    'progress',
    (before) => before.asked === kind,
  )
  const data = last?.data
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let current = true
    getProgress(kind).then(
      (latest) => {
        if (!current) return
        setLast({ asked: kind, data: latest })
        setError('')
        setLoading(false)
      },
      (problem) => {
        if (!current) return
        setError(messageOf(problem))
        setLoading(false)
      },
    )
    return () => {
      current = false
    }
  }, [kind, asked, setLast])

  function choose(next: string) {
    history.replaceState(null, '', `#/progress?${new URLSearchParams({ kind: next })}`)
    setLoading(true)
    setKind(next)
  }

  function retry() {
    setLoading(true)
    setAsked(asked + 1)
  }

  return (
    <main className="page insights">
      <h1>Insights</h1>
      <InsightsTabs page="progress" />
      {error ? (
        <div className="empty">
          <p className="error" role="alert">{error}</p>
          <button type="button" onClick={retry}>Try again</button>
        </div>
      ) : data ? (
        <div className={loading ? 'insight-list stale' : 'insight-list'} aria-busy={loading}>
          <Loaded data={data} onChoose={choose} />
        </div>
      ) : (
        <div className="loading" aria-busy="true" aria-label="Loading your progress">
          {[0, 1, 2].map((index) => (
            <div key={index} className="insight-shape skeleton" />
          ))}
        </div>
      )}
    </main>
  )
}

function Loaded({ data, onChoose }: { data: Progress; onChoose: (kind: string) => void }) {
  const { kinds, kind, group, to_next, rating, measures, practice } = data
  const chosen = kinds.find(({ key }) => key === kind)
  if (!chosen) {
    return (
      <div className="empty">
        <p>No rated games yet. Import some from Chess.com or Lichess.</p>
        <a href="#/">Go to your games</a>
      </div>
    )
  }
  return (
    <>
      {kinds.length > 1 && (
        <div className="filters">
          <select
            aria-label="Kind of game"
            value={chosen.key}
            onChange={(event) => onChoose(event.target.value)}
          >
            {kinds.map(({ key, name, games }) => (
              <option key={key} value={key}>{name} ({count(games, 'game')})</option>
            ))}
          </select>
        </div>
      )}
      <p className="muted" role="status">
        From {chosen.games.toLocaleString('en')} rated {chosen.name} games, in groups of {group}.{' '}
        {chosen.games < 2 * group
          ? `Comparing starts at ${2 * group}.`
          : `The next group is full after ${count(to_next, 'more game', 'more games')}.`}
      </p>
      {rating && <RatingSection rating={rating} group={group} />}
      {chosen.games >= group &&
        measures.map((measure) => <MeasureSection key={measure.key} measure={measure} />)}
      <PracticeSection practice={practice} />
      <HowCompared group={group} />
    </>
  )
}

interface PartProps {
  id: string
  title: string
  headline: string
  note?: string | null
  about?: string
  children?: ReactNode
}

function Part({ id, title, headline, note, about, children }: PartProps) {
  return (
    <section className="insight" aria-labelledby={id}>
      <div>
        <small>{title}</small>
        <h2 id={id}>{headline}</h2>
        {note && <p>{note}</p>}
        {about && <p className="muted">{about}</p>}
      </div>
      <div className="insight-charts">{children}</div>
    </section>
  )
}

function RatingSection({ rating, group }: { rating: Rating; group: number }) {
  const { days, swing } = rating
  const [first, last] = [days[0], days[days.length - 1]]
  return (
    <Part
      id="progress-rating"
      title="Rating"
      headline={
        first === last
          ? `${last.rating} on ${dayName(last.day)}`
          : `From ${first.rating} on ${dayName(first.day)} to ${last.rating} on ${dayName(last.day)}`
      }
      about={
        swing === null
          ? undefined
          : `Within ${group} games your rating usually covers about ${swing} points, so a climb or fall of that size doesn't say much yet.`
      }
    >
      {days.length > 1 && (
        <>
          <RatingChart rating={rating} />
          <details>
            <summary>Show numbers</summary>
            <div className="numbers tall">
              <table>
                <caption>Rating at the end of each day</caption>
                <thead>
                  <tr><th>Day</th><th>Rating</th></tr>
                </thead>
                <tbody>
                  {days.toReversed().map(({ day, rating }) => (
                    <tr key={day}><th>{dayName(day)}</th><td>{rating}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </>
      )}
    </Part>
  )
}

function MeasureSection({ measure }: { measure: Measure }) {
  const { key, title, headline, note, about, unit, points } = measure
  return (
    <Part id={`progress-${key}`} title={title} headline={headline} note={note} about={about}>
      {points.length > 1 && (
        <>
          <GroupChart measure={measure} />
          <details>
            <summary>Show numbers</summary>
            <div className="numbers">
              <table>
                <caption>{title}, by group</caption>
                <thead>
                  <tr><th>Games</th><th>In 100 {unit}</th><th>Count</th><th>Range of luck</th></tr>
                </thead>
                <tbody>
                  {points.map((point, index) => (
                    <tr key={point.from + index}>
                      <th>{daysText(point)}</th>
                      <td>{per100(point.rate)}</td>
                      <td>
                        {point.count.toLocaleString('en')} of {point.of.toLocaleString('en')}
                      </td>
                      <td>{per100(point.low)} to {per100(point.high)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </>
      )}
    </Part>
  )
}

function PracticeSection({ practice }: { practice: Practice }) {
  const { days, last_28, first, weeks, puzzles } = practice
  if (first === null) {
    return (
      <Part id="progress-practice" title="Practice" headline="No practice yet">
        <p><a href="#/train">Start today's session</a></p>
      </Part>
    )
  }
  const kinds = Object.keys(weeks[0]?.amounts ?? {})
  return (
    <Part
      id="progress-practice"
      title="Practice"
      headline={
        days === last_28
          ? `You practiced on ${count(days, 'day')} so far`
          : `You practiced on ${last_28} of the last 28 days`
      }
      note={
        puzzles.learned > 0
          ? `${puzzles.learned} of the ${puzzles.tried} puzzles you tried were right 3 times in a row, over 10 days or more.`
          : null
      }
      about="There is no success rate here. The puzzles you miss come back sooner, so it would drop even while you learn."
    >
      {weeks.length > 1 && <WeekBars weeks={weeks} />}
      <details>
        <summary>Show numbers</summary>
        <div className="numbers">
          <table>
            <caption>Practice by week</caption>
            <thead>
              <tr><th>Week of</th><th>Days</th>{kinds.map((name) => <th key={name}>{name}</th>)}</tr>
            </thead>
            <tbody>
              {weeks.map((week) => (
                <tr key={week.start}>
                  <th>{dayName(week.start)}</th>
                  <td>{week.days}</td>
                  {kinds.map((name) => <td key={name}>{week.amounts[name]}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </Part>
  )
}

function HowCompared({ group }: { group: number }) {
  return (
    <details className="how-counted">
      <summary>How this is compared</summary>
      <ul>
        <li>
          Your games are put in groups of {group}, oldest first. Only full groups count, so the result
          doesn't change with every game.
        </li>
        <li>
          The first group is compared with the newest. From 6 groups on, it's the first third with the
          newest third, which shows smaller changes.
        </li>
        <li>
          The line through each dot is how far luck alone could move it. If the lines of two groups
          overlap, the difference between them could be luck.
        </li>
        <li>Bad moves and winning games need games that are fully analyzed, with the same Stockfish settings.</li>
        <li>Opponents get stronger when your rating goes up, so staying the same can be progress too.</li>
        <li>This shows if something changed, not why. It can't tell if practice was the reason.</li>
        <li>Practice with only a hint or the answer shown isn't counted.</li>
      </ul>
    </details>
  )
}
