import { useEffect, useState } from 'react'
import { clockText } from '../../lib/evals'
import { messageOf, shortDate, toDateInput } from '../../lib/format'
import { useLast } from '../../lib/useLast'
import { filterFrom, filterQuery, practiceLink } from '../puzzles/filter'
import type { PuzzleFilter } from '../puzzles/filter'
import { getInsights } from './api'
import type { Insights, OpeningCount, PracticeSet, Section, TacticCount } from './api'
import { Bars } from './Bars'
import { InsightsTabs } from './InsightsTabs'
import { count, daysBefore, rateText } from './numbers'
import { PaceChart } from './PaceChart'
import { Split } from './Split'
import './insights.css'

const PERIODS = [30, 90]
const COLORS = [
  { value: undefined, name: 'Both colors' },
  { value: 'white', name: 'White' },
  { value: 'black', name: 'Black' },
]
/** How the buttons name their puzzles in a section with several sets. */
const SET_NAMES: Record<string, string> = {
  opening: 'the opening',
  middlegame: 'the middlegame',
  endgame: 'the endgame',
  obvious: 'obvious ones',
  subtle: 'subtle ones',
}

/** Shows where the user goes wrong, each with the puzzles to work on it. */
export function InsightsPage() {
  const [filter, setFilter] = useState<PuzzleFilter>(() => {
    const { time_class, color, since } = filterFrom(location.hash)
    return { ...(time_class && { time_class }), ...(color && { color }), ...(since && { since }) }
  })
  /** Remembers its filter, so the page can tell when it's out of date. */
  const [loaded, setLoaded] = useLast<{ data: Insights; filter: PuzzleFilter }>(
    'insights',
    (last) => filterQuery(last.filter) === filterQuery(filter),
  )
  const [failed, setFailed] = useState<{ message: string; filter: PuzzleFilter } | null>(null)

  useEffect(() => {
    let current = true
    getInsights(toDateInput(new Date()), filter).then(
      (data) => {
        if (current) setLoaded({ data, filter })
      },
      (problem) => {
        if (current) setFailed({ message: messageOf(problem), filter })
      },
    )
    return () => {
      current = false
    }
  }, [filter, setLoaded])

  function change(next: PuzzleFilter) {
    const wanted = Object.fromEntries(Object.entries(next).filter(([, value]) => value))
    history.replaceState(null, '', `#/insights${filterQuery(wanted)}`)
    setFilter(wanted)
  }

  const error = failed?.filter === filter ? failed.message : ''
  const data = loaded?.data
  return (
    <main className="page insights">
      <h1>Insights</h1>
      <InsightsTabs page="insights" />
      {error && (
        <div className="empty">
          <p className="error" role="alert">{error}</p>
          <button type="button" onClick={() => change({ ...filter })}>
            Try again
          </button>
          {Object.keys(filter).length > 0 && (
            <button type="button" onClick={() => change({})}>
              Clear filters
            </button>
          )}
        </div>
      )}
      {!data && !error && (
        <div className="loading" aria-busy="true" aria-label="Loading insights">
          {[0, 1, 2].map((index) => (
            <div key={index} className="insight-shape skeleton" />
          ))}
        </div>
      )}
      {data && !error && (
        <Loaded
          data={data}
          filter={filter}
          stale={loaded.filter !== filter}
          onChange={change}
        />
      )}
    </main>
  )
}

interface LoadedProps {
  data: Insights
  filter: PuzzleFilter
  /** The numbers are still the ones from before the last change. */
  stale: boolean
  onChange: (filter: PuzzleFilter) => void
}

function Loaded({ data, filter, stale, onChange }: LoadedProps) {
  const { games, sections } = data
  if (data.all_games === 0) {
    return (
      <div className="empty">
        <p>No games yet. Import some from Chess.com or Lichess.</p>
        <a href="#/">Go to your games</a>
      </div>
    )
  }
  const shown = { ...filter, time_class: data.time_class === 'all' ? undefined : data.time_class }
  return (
    <>
      <Filters data={data} filter={filter} onChange={onChange} />
      <div className={stale ? 'insight-list stale' : 'insight-list'} aria-busy={stale}>
        <p className="muted" role="status">{basis(games)}</p>
        {games.total === 0 ? (
          <div className="empty">
            <p>No games match these filters.</p>
            <button type="button" onClick={() => onChange({})}>
              Clear filters
            </button>
          </div>
        ) : (
          <>
            {data.clock !== 'ok' && sections.length > 0 && (
              <p className="muted">
                {data.clock === 'none'
                  ? 'No clock data in these games, so there is nothing about your time.'
                  : 'To see how you use your time, choose one game type. Their clocks are too different to mix.'}
              </p>
            )}
            {sections.map((section) => (
              <Insight key={section.key} section={section} filter={shown} />
            ))}
            {sections.length > 0 && <HowCounted />}
          </>
        )}
      </div>
    </>
  )
}

/** Says which games the numbers come from, and what is missing. */
function basis({ total, checked, failed, first_played, last_played }: Insights['games']): string {
  if (total === 0) return ''
  const waiting = total - checked - failed
  const parts = []
  if (checked === 0) {
    parts.push(waiting ? 'These games are still being analyzed. Come back in a while.' : '')
  } else {
    const [from, to] = [first_played, last_played].map((day) => shortDate(day).replace('Today', 'today'))
    const dates = first_played === null ? '' : from === to ? `, ${from}` : `, ${from} to ${to}`
    parts.push(
      checked === total
        ? `From ${count(checked, 'game')}${dates}.`
        : `From ${checked} of ${count(total, 'game')}${dates}.`,
    )
    if (waiting) parts.push(`${waiting} still being analyzed.`)
  }
  if (failed) parts.push(`${failed} couldn't be analyzed.`)
  return parts.filter(Boolean).join(' ')
}

function Filters({ data, filter, onChange }: Omit<LoadedProps, 'stale'>) {
  const now = new Date()
  const periods = PERIODS.map((days) => ({
    value: toDateInput(daysBefore(now, days)),
    name: `Last ${days} days`,
  }))
  const custom = filter.since && !periods.some(({ value }) => value === filter.since)
  // The server picks a type when none is asked for.
  const type = filter.time_class ?? data.time_class
  return (
    <div className="filters">
      <select
        aria-label="Period"
        value={filter.since ?? ''}
        onChange={(event) => onChange({ ...filter, since: event.target.value })}
      >
        <option value="">All time</option>
        {periods.map(({ value, name }) => (
          <option key={value} value={value}>{name}</option>
        ))}
        {custom && <option value={filter.since}>Since {filter.since}</option>}
      </select>
      {data.time_classes.length > 1 && (
        <div className="switch" role="group" aria-label="Game type">
          {[...data.time_classes, 'all'].map((name) => (
            <button
              key={name}
              type="button"
              aria-pressed={type === name}
              onClick={() => onChange({ ...filter, time_class: name })}
            >
              {name}
            </button>
          ))}
        </div>
      )}
      <div className="switch" role="group" aria-label="Your color">
        {COLORS.map(({ value, name }) => (
          <button
            key={name}
            type="button"
            aria-pressed={filter.color === value}
            onClick={() => onChange({ ...filter, color: value })}
          >
            {name}
          </button>
        ))}
      </div>
    </div>
  )
}

function Insight({ section, filter }: { section: Section; filter: PuzzleFilter }) {
  const { title, headline, about, note, lead, groups, pace, split, openings, tactics, practice } =
    section
  const id = `insight-${section.key}`
  return (
    <section className={lead ? 'insight lead' : 'insight'} aria-labelledby={id}>
      <div>
        <small>{title}</small>
        <h2 id={id}>{headline}</h2>
        {note && <p>{note}</p>}
        <p className="muted">{about}</p>
        <Practice sets={practice} filter={filter} lead={lead} />
      </div>
      <div className="insight-charts">
        {pace.length > 1 && <PaceChart points={pace} />}
        {split.length > 0 && <Split parts={split} />}
        {groups.some(({ bars }) => bars.some((bar) => bar.enough)) && <Bars groups={groups} />}
        {openings.length > 0 && <Openings rows={openings} />}
        {tactics.length > 0 && <Tactics rows={tactics} filter={filter} />}
        {(groups.length > 0 || pace.length > 1) && <Numbers section={section} />}
      </div>
    </section>
  )
}

function Practice({
  sets, filter, lead,
}: {
  sets: PracticeSet[]
  filter: PuzzleFilter
  lead: boolean
}) {
  const ready = sets.filter((set) => set.ready > 0)
  if (sets.length === 0) return null
  if (ready.length === 0) {
    const any = sets.some((set) => set.total > 0)
    return <p className="muted">{any ? "You're caught up on these puzzles." : 'No puzzles for this yet.'}</p>
  }
  return (
    <p className="practice">
      {ready.map((set) => (
        <a
          key={set.practice}
          className={lead ? 'go' : undefined}
          href={practiceLink({ ...filter, practice: set.practice })}
        >
          {sets.length === 1
            ? `Practice ${set.ready === 1 ? 'this puzzle' : `these ${set.ready} puzzles`}`
            : `Practice ${SET_NAMES[set.practice] ?? set.practice} (${set.ready})`}
        </a>
      ))}
    </p>
  )
}

function Openings({ rows }: { rows: OpeningCount[] }) {
  return (
    <ul className="insight-openings">
      {rows.map((row) => (
        <li key={`${row.color} ${row.line.join('-')}`}>
          <span
            className={`side ${row.color}`}
            role="img"
            aria-label={`You played ${row.color}`}
            title={`You played ${row.color}`}
          />
          <a href={`#/openings/${row.color}/${row.line.join('-')}`}>{row.name}</a>
          <span className="muted">
            {count(row.games, 'game')}: {row.won} won, {row.lost} lost
            {row.draw > 0 && `, ${count(row.draw, 'draw')}`}
          </span>
        </li>
      ))}
    </ul>
  )
}

/** Each kind with its own puzzles. One puzzle can count as both missed and allowed. */
function Tactics({ rows, filter }: { rows: TacticCount[]; filter: PuzzleFilter }) {
  return (
    <table className="insight-tactics">
      <thead>
        <tr><th>Tactic</th><th>Missed</th><th>Allowed</th><th aria-label="Practice" /></tr>
      </thead>
      <tbody>
        {rows.map(({ name, missed, allowed, practice }) => (
          <tr key={name}>
            <th scope="row">{name}</th>
            <td>{missed}</td>
            <td>{allowed}</td>
            <td>
              {practice.ready > 0 ? (
                <a
                  href={practiceLink({ ...filter, practice: practice.practice })}
                  aria-label={`Practice ${name.toLowerCase()}, ${count(practice.ready, 'puzzle')}`}
                >
                  Practice {practice.ready}
                </a>
              ) : (
                <span className="muted">Caught up</span>
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

/** The same numbers as the charts, for reading instead of looking. */
function Numbers({ section: { groups, pace } }: { section: Section }) {
  return (
    <details>
      <summary>Show numbers</summary>
      {pace.length > 1 && (
        <div className="numbers">
          <table>
            <caption>Usual time left</caption>
            <thead>
              <tr><th>Move</th><th>You</th><th>Opponents</th><th>Games</th></tr>
            </thead>
            <tbody>
              {pace
                .filter(({ move }) => move % 5 === 0)
                .map((point) => (
                  <tr key={point.move}>
                    <th>{point.move}</th>
                    <td>{clockText(point.you)}</td>
                    <td>{clockText(point.them)}</td>
                    <td>{point.games}</td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      )}
      {groups.map(({ title, bars }) => (
        <div key={title} className="numbers">
          <table>
            <caption>{title}</caption>
            <thead>
              <tr><th /><th>Bad</th><th>Blunders</th><th>Mistakes</th><th>Moves</th><th>Games</th></tr>
            </thead>
            <tbody>
              {bars.map((bar) => (
                <tr key={bar.name}>
                  <th>{bar.name}</th>
                  <td>{bar.enough ? rateText(bar) : '–'}</td>
                  <td>{bar.blunders}</td>
                  <td>{bar.bad - bar.blunders}</td>
                  <td>{bar.moves}</td>
                  <td>{bar.games}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}
    </details>
  )
}

function HowCounted() {
  return (
    <details className="how-counted">
      <summary>How this is counted</summary>
      <ul>
        <li>A bad move is a mistake or a blunder.</li>
        <li>Bars leave out positions where you were already clearly winning or losing, above 90% or below 10%.</li>
        <li>Clearly better means a winning chance of 70% or more. Clearly winning means 80% or more.</li>
        <li>
          A headline only claims a difference when each side has at least 100 moves from 20 games with 10 bad
          moves, and the difference is too big to be put down to luck.
        </li>
        <li>These numbers show where you slip, not why. A move can count in more than one section.</li>
        <li>Practice covers the whole game, so it can hold more puzzles than the bars show.</li>
      </ul>
    </details>
  )
}
