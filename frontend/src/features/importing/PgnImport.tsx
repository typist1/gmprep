import { useState } from 'react'
import type { FormEvent } from 'react'
import type { Color } from '../../api'
import { formatDate, messageOf } from '../../lib/format'
import { importPgn, previewPgn } from './api'
import type { PgnPreview } from './api'
import { summarize } from './news'

export function PgnImport({ onImported }: { onImported: () => void }) {
  const [text, setText] = useState('')
  const [games, setGames] = useState<PgnPreview[] | null>(null)
  const [colors, setColors] = useState<Record<number, Color>>({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [summary, setSummary] = useState('')

  function changeText(value: string) {
    setText(value)
    setGames(null)
    setError('')
    setSummary('')
  }

  async function preview(submitted: FormEvent) {
    submitted.preventDefault()
    setError('')
    setBusy(true)
    try {
      const found = await previewPgn(text)
      const suggested: Record<number, Color> = {}
      found.forEach((game, index) => {
        if (game.suggested_color) suggested[index] = game.suggested_color
      })
      setColors(suggested)
      setGames(found)
      if (found.length === 0) setError('No games found in that text.')
    } catch (problem) {
      setError(messageOf(problem))
    } finally {
      setBusy(false)
    }
  }

  const usable = (games ?? []).flatMap((game, index) => (game.error ? [] : [index]))
  const missing = usable.filter((index) => !colors[index]).length

  async function save() {
    setError('')
    setBusy(true)
    try {
      const chosen = usable.map((index) => ({ pgn: games![index].pgn, color: colors[index] }))
      const counts = await importPgn(chosen)
      changeText('')
      setSummary(`Finished: ${summarize(counts)}`)
    } catch (problem) {
      setError(messageOf(problem))
    } finally {
      setBusy(false)
      onImported()
    }
  }

  return (
    <form onSubmit={preview}>
      <fieldset disabled={busy}>
        <label className="field">
          <span className="label">PGN (one or more games)</span>
          <textarea
            rows={8}
            value={text}
            onChange={(e) => changeText(e.target.value)}
            spellCheck={false}
            required
          />
        </label>
        <div className="row">
          <label className="field">
            <span className="label">Or open a file</span>
            <input
              type="file"
              accept=".pgn,.txt"
              onChange={async (e) => {
                const file = e.target.files?.[0]
                if (file) changeText(await file.text())
              }}
            />
          </label>
        </div>
        {!games?.length && (
          <button className="go" type="submit">
            {busy ? 'Reading…' : 'Find games'}
          </button>
        )}

        {!!games?.length && (
          <>
            <h2>Which side did you play?</h2>
            <ul className="preview">
              {games.map((game, index) => (
                <li key={index}>
                  <div>
                    <strong>
                      {game.white ?? 'Unknown'} vs {game.black ?? 'Unknown'}
                    </strong>
                    <span className="hint">
                      {game.error
                        ? `Can't import: ${game.error}`
                        : `${game.date_played ? formatDate(game.date_played) : 'Date unknown'}, ${Math.ceil(game.ply_count! / 2)} moves`}
                    </span>
                  </div>
                  {!game.error && (
                    <div className="switch" role="group" aria-label={`Your side in game ${index + 1}`}>
                      {(['white', 'black'] as const).map((color) => (
                        <button
                          key={color}
                          type="button"
                          aria-pressed={colors[index] === color}
                          onClick={() => setColors({ ...colors, [index]: color })}
                        >
                          {color}
                        </button>
                      ))}
                    </div>
                  )}
                </li>
              ))}
            </ul>
            {usable.some((index) => games[index].no_clocks) && (
              <p className="hint">
                {usable.length === 1 ? 'This game has' : 'Some games have'} no clock times. On
                Chess.com, turn on timestamps before you copy the PGN, or import by username.
              </p>
            )}
            <button
              className="go"
              type="button"
              disabled={usable.length === 0 || missing > 0}
              onClick={save}
            >
              {busy ? 'Saving…' : `Save ${usable.length} ${usable.length === 1 ? 'game' : 'games'}`}
            </button>
            {missing > 0 && <p className="hint">Pick your side for {missing} more.</p>}
          </>
        )}
      </fieldset>
      {error && <p className="error" role="alert">{error}</p>}
      {summary && <p role="status">{summary}</p>}
    </form>
  )
}
