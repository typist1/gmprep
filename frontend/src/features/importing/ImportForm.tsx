import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import type { Site, TimeClass } from '../../api'
import { messageOf, oneMonthBefore, startOfDay, toDateInput } from '../../lib/format'
import { getAccounts, importGames } from './api'
import type { Account, ImportEvent, ImportResult } from './api'
import { AutoImport } from './AutoImport'
import { summarize } from './news'

const SITES: { value: Site; label: string }[] = [
  { value: 'chess.com', label: 'Chess.com' },
  { value: 'lichess', label: 'Lichess' },
]
const TIME_CLASSES: TimeClass[] = ['bullet', 'blitz', 'rapid', 'classical', 'daily']

/** Chess.com has no classical games. */
function typesFor(site: Site): TimeClass[] {
  return TIME_CLASSES.filter((name) => name !== 'classical' || site === 'lichess')
}

/** What the import did so far. Empty if it failed before finding any games. */
function resultText(event: ImportEvent): string {
  const { type, saved, already_had, skipped } = event
  const empty = saved + already_had === 0 && Object.keys(skipped).length === 0
  if (type === 'error' && empty) return ''
  if (type !== 'done') return summarize(event)
  return `Finished: ${empty ? 'no games match these filters.' : summarize(event)}`
}

export function ImportForm({
  onStart,
  onImported,
  onProgress,
}: {
  onStart: () => void
  onImported: (result: ImportResult) => void
  onProgress: (message: string) => void
}) {
  const [accounts, setAccounts] = useState<Account[]>([])
  const [site, setSite] = useState<Site>('chess.com')
  const [username, setUsername] = useState('')
  const [mode, setMode] = useState<'dates' | 'count' | 'all'>('dates')
  const [since, setSince] = useState(() => toDateInput(oneMonthBefore(new Date())))
  const [until, setUntil] = useState(() => toDateInput(new Date()))
  const [count, setCount] = useState('50')
  const [chosen, setChosen] = useState<TimeClass[]>(['bullet', 'blitz', 'rapid'])
  const [running, setRunning] = useState(false)
  const [event, setEvent] = useState<ImportEvent | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    // Only used for suggestions. The game list reports connection problems.
    getAccounts().then(setAccounts, () => {})
  }, [])

  const available = typesFor(site)
  const selected = available.filter((name) => chosen.includes(name))

  function toggle(name: TimeClass) {
    setChosen((now) => (now.includes(name) ? now.filter((n) => n !== name) : [...now, name]))
  }

  async function submit(submitted: FormEvent) {
    submitted.preventDefault()
    setEvent(null)
    if (selected.length === 0) return setError('Choose at least one game type.')
    if (mode === 'dates' && since > until) {
      return setError('The start date must be before the end date.')
    }
    setError('')
    setRunning(true)
    onProgress('Importing games')
    onStart()
    let last: ImportEvent | null = null
    let failure = ''
    try {
      await importGames(
        {
          site,
          username: username.trim(),
          mode,
          time_classes: selected,
          ...(mode === 'dates'
            ? { since: startOfDay(since), until: startOfDay(until, 1) }
            : mode === 'count' && { count: Number(count) }),
        },
        (update) => {
          last = update
          setEvent(update)
          onProgress(`Importing games: ${summarize(update)}${mode === 'all' ? '. Keep this page open' : ''}`)
          if (update.type === 'error') failure = update.message ?? 'The import failed.'
        },
      )
    } catch (problem) {
      failure = messageOf(problem)
    } finally {
      setRunning(false)
      onProgress('')
      setError(failure)
      onImported({ error: failure, summary: last ? resultText(last) : '' })
      getAccounts().then(setAccounts, () => {})
    }
  }

  return (
    <>
      <form onSubmit={submit}>
        <fieldset disabled={running}>
          <div className="row">
            <div className="field">
              <span className="label" id="site-label">Site</span>
              <div className="switch" role="group" aria-labelledby="site-label">
                {SITES.map(({ value, label }) => (
                  <button
                    key={value}
                    type="button"
                    aria-pressed={site === value}
                    onClick={() => setSite(value)}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>
            <label className="field grow">
              <span className="label">Your username</span>
              <input
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                list="known-usernames"
                autoComplete="off"
                autoCapitalize="none"
                spellCheck={false}
                required
              />
            </label>
            <datalist id="known-usernames">
              {accounts
                .filter((account) => account.site === site)
                .map((account) => (
                  <option key={account.id} value={account.username} />
                ))}
            </datalist>
          </div>

          <div className="row">
            <div className="field">
              <span className="label" id="mode-label">Which games</span>
              <div className="switch" role="group" aria-labelledby="mode-label">
                <button type="button" aria-pressed={mode === 'dates'} onClick={() => setMode('dates')}>
                  Date range
                </button>
                <button type="button" aria-pressed={mode === 'count'} onClick={() => setMode('count')}>
                  Last N games
                </button>
                <button
                  type="button"
                  aria-pressed={mode === 'all'}
                  onClick={() => {
                    setMode('all')
                    setChosen(TIME_CLASSES)
                  }}
                >
                  All games
                </button>
              </div>
            </div>
            {mode === 'dates' && (
              <>
                <label className="field">
                  <span className="label">From</span>
                  <input type="date" value={since} max={until} required onChange={(e) => setSince(e.target.value)} />
                </label>
                <label className="field">
                  <span className="label">To</span>
                  <input type="date" value={until} min={since} required onChange={(e) => setUntil(e.target.value)} />
                </label>
              </>
            )}
            {mode === 'count' && (
              <label className="field">
                <span className="label">Number of games</span>
                <input
                  type="number"
                  min={1}
                  max={5000}
                  value={count}
                  required
                  onChange={(e) => setCount(e.target.value)}
                />
              </label>
            )}
          </div>

          <div className="field">
            <span className="label" id="types-label">Game types</span>
            <div className="checks" role="group" aria-labelledby="types-label">
              {available.map((name) => (
                <label key={name}>
                  <input type="checkbox" checked={chosen.includes(name)} onChange={() => toggle(name)} />
                  {name}
                </label>
              ))}
            </div>
          </div>

          {mode === 'all' && (
            <p className="hint">
              Every standard game on this account, without variants. Analyzing takes about a minute
              for each game, so thousands of them take days. The newest go first.
            </p>
          )}

          <button className="go" type="submit">
            {running ? 'Importing…' : 'Import games'}
          </button>
        </fieldset>

        {site === 'chess.com' && (
          <p className="hint">Chess.com can take up to a day to share your newest games.</p>
        )}
        {error && <p className="error" role="alert">{error}</p>}
        {event && resultText(event) && <p role="status">{resultText(event)}</p>}
        {running && event?.type === 'notice' && <p className="hint">{event.message}</p>}
      </form>
      <AutoImport
        accounts={accounts}
        typesFor={typesFor}
        onChange={(changed) =>
          setAccounts((all) => all.map((old) => (old.id === changed.id ? changed : old)))
        }
      />
    </>
  )
}
