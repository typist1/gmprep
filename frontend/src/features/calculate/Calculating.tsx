import { useState } from 'react'
import { Check } from 'lucide-react'
import type { Color } from '../../api'
import { messageOf, shortDate } from '../../lib/format'
import { Board } from '../../components/Board'
import { EvalBar } from '../../components/EvalBar'
import { evalText } from '../../lib/evals'
import { Line } from '../../components/Line'
import { describeLine } from '../../lib/tree'
import { severity } from '../../lib/words'
import { checkLine, VERDICTS } from './api'
import type { Checked, Position } from './api'
import { loadDraft, saveDraft } from './drafts'
import type { Draft } from './drafts'
import { readCandidates, readLine } from './notation'
import type { Typed } from './notation'
import { STANDING, verdict } from './words'

interface Props {
  position: Position
  onNext: () => void
}

/** One position. The board stands still until the user has written down their line. */
export function Calculating({ position, onNext }: Props) {
  const { color, fen_before: fen } = position
  const [draft, setDraft] = useState(() => loadDraft(position.id))
  const [started] = useState(() => performance.now())
  const [checking, setChecking] = useState(false)
  const [checked, setChecked] = useState<Checked | null>(null)
  const [error, setError] = useState('')
  /** Moves from the position that are on the board, once there's an answer. */
  const [shown, setShown] = useState<string[]>([])

  const candidates = readCandidates(fen, draft.candidates)
  const line = readLine(fen, draft.line)
  const ready = line.moves.length > 0 && !line.error && !candidates.error && !!draft.verdict

  function change(part: Partial<Draft>) {
    const next = { ...draft, ...part }
    setDraft(next)
    saveDraft(position.id, next)
  }

  async function send(giveUp: boolean) {
    setChecking(true)
    setError('')
    try {
      const seconds = (performance.now() - started) / 1000
      setChecked(
        await checkLine(position.id, {
          candidates: giveUp ? [] : candidates.moves,
          line: giveUp ? [] : line.moves,
          verdict: giveUp ? null : draft.verdict,
          seconds,
        }),
      )
      saveDraft(position.id, null)
    } catch (problem) {
      setError(messageOf(problem))
    } finally {
      setChecking(false)
    }
  }

  function submit() {
    if (ready && !checking) send(false)
  }

  const best = checked?.answer.top_moves[0]
  const at = shown.length ? describeLine(fen, shown).at(-1)! : null
  const other: Color = color === 'white' ? 'black' : 'white'
  const player = (side: Color) => (
    <div className="player">
      <span>{position[side] ?? 'Unknown'}</span>
      <small>{position[`${side}_rating`] ?? 'No rating'}</small>
    </div>
  )
  const date = shortDate(position.date_played)

  return (
    <main className="review">
      <section className="board-side">
        {player(other)}
        <EvalBar
          value={best ? { ...best, win: color === 'white' ? best.win : 100 - best.win } : null}
          orientation={color}
          hidden={!best}
        />
        <Board
          fen={at?.fen ?? fen}
          lastMove={at?.uci ?? position.last_move}
          label={null}
          orientation={color}
          arrows={best && !at ? [{ uci: best.move, color: 'best' }] : []}
          animate
          locked
          onMove={() => {}}
        />
        {player(color)}
      </section>
      <aside className="panel">
        {checked ? (
          <Answer
            position={position}
            line={checked.result ? line.moves : []}
            checked={checked}
            moved={shown.length > 0}
            onShow={setShown}
          />
        ) : (
          <div className="answered calculation">
            <h1>{color === 'white' ? 'White' : 'Black'} to move</h1>
            <p className="muted">
              Work it out in your head and write it down. The pieces stay where they are. From a{' '}
              {position.time_class} game, {date === 'Today' ? 'today' : date}.
            </p>
            <Moves
              label="Moves worth considering"
              hint="Nf3, Bc4, h3"
              value={draft.candidates}
              typed={candidates}
              onChange={(text) => change({ candidates: text })}
              onEnter={submit}
            />
            <Moves
              label="Your line, with your opponent's best replies"
              hint="Nf3 Nc6 Bc4"
              value={draft.line}
              typed={line}
              onChange={(text) => change({ line: text })}
              onEnter={submit}
            />
            <fieldset className="standing">
              <legend>At the end of your line</legend>
              {VERDICTS.map((name) => (
                <label key={name}>
                  <input
                    type="radio"
                    name="verdict"
                    checked={draft.verdict === name}
                    onChange={() => change({ verdict: name })}
                  />
                  {STANDING[name]}
                </label>
              ))}
            </fieldset>
          </div>
        )}
        {error && <p className="error" role="alert">{error}</p>}
        <div className="nav at-end">
          {checked ? (
            <button type="button" className="go" autoFocus onClick={onNext}>
              Next position
            </button>
          ) : (
            <>
              <button type="button" className="wide" disabled={checking} onClick={() => send(true)}>
                Show answer
              </button>
              <button type="button" className="go" disabled={!ready || checking} onClick={submit}>
                {checking ? 'Checking your line' : 'Check my line'}
              </button>
            </>
          )}
        </div>
      </aside>
    </main>
  )
}

interface MovesProps {
  label: string
  hint: string
  value: string
  typed: Typed
  onChange: (text: string) => void
  onEnter: () => void
}

function Moves({ label, hint, value, typed, onChange, onEnter }: MovesProps) {
  // A move that is still being typed isn't wrong yet.
  const [away, setAway] = useState(true)
  return (
    <label className="written">
      <span>{label}</span>
      <textarea
        rows={2}
        value={value}
        placeholder={hint}
        spellCheck={false}
        autoCapitalize="off"
        autoCorrect="off"
        maxLength={300}
        aria-invalid={away && !!typed.error}
        onFocus={() => setAway(false)}
        onBlur={() => setAway(true)}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={(event) => {
          if (event.key !== 'Enter') return
          event.preventDefault()
          onEnter()
        }}
      />
      <small className={away && typed.error ? 'error' : 'muted'}>
        {(away && typed.error) || (typed.moves.length ? `${typed.moves.length} read` : ' ')}
      </small>
    </label>
  )
}

interface AnswerProps {
  position: Position
  line: string[]
  checked: Checked
  /** Whether a line is on the board instead of the position. */
  moved: boolean
  onShow: (moves: string[]) => void
}

function Answer({ position, line, checked, moved, onShow }: AnswerProps) {
  const { fen_before: fen, color } = position
  const { result, answer } = checked
  const { title, notes } = verdict(fen, line, checked)
  const best = answer.top_moves[0]
  const broke = result?.broke
  // From where it broke: what was stronger there, or what the wrong first move runs into.
  const start = broke ? (broke.index ? line.slice(0, broke.index) : line.slice(0, 1)) : []
  const instead = broke ? (broke.index ? broke.better : broke.reply) : []
  return (
    <div className="answered">
      <div className="verdict">
        <div role="status">
          <h1 className={result?.held ? 'solved' : undefined}>
            {result?.held && <Check size={20} aria-hidden="true" />}
            {title}
          </h1>
          {notes.map((note) => (
            <p key={note} className="muted">{note}</p>
          ))}
        </div>
        <h2>Best play</h2>
        <Line fen={fen} moves={best.line} score={evalText(best)} best orientation={color} onPlay={onShow} />
        {line.length > 0 && (
          <>
            <h2>Your line</h2>
            <Line
              fen={fen}
              moves={line}
              score={result!.held ? evalText(result!.end) : ''}
              orientation={color}
              onPlay={onShow}
            />
          </>
        )}
        {instead.length > 0 && (
          <>
            <h2>{broke!.index ? 'Where it breaks' : 'What it runs into'}</h2>
            <Line
              fen={describeLine(fen, start).at(-1)!.fen}
              moves={instead}
              score=""
              orientation={color}
              onPlay={(moves) => onShow([...start, ...moves])}
            />
          </>
        )}
        <p className="muted afterword">
          In the game you played {answer.san}
          {answer.label && answer.label !== 'good' ? `, ${severity(answer.label, answer.win_lost ?? 0)}` : ''}.
        </p>
        <div className="actions calculation-actions">
          <a href={`#/games/${answer.game_id}/${answer.ply}`} target="_blank" rel="noreferrer">
            See the full game
          </a>
          {moved && (
            <button type="button" onClick={() => onShow([])}>
              Back to the position
            </button>
          )}
        </div>
      </div>
    </div>
  )
}
