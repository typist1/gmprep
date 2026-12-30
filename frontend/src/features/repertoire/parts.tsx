import { useState } from 'react'
import type { FormEvent } from 'react'
import type { Color } from '../../api'
import { lastMoves, myPlies, sanOf } from '../../lib/choices'
import { shortDate } from '../../lib/format'
import { describeLine } from '../../lib/tree'
import { START, moveNumber, positionOf } from '../../lib/walk'
import { OthersNote, OthersSwitch } from '../explorer/parts'
import type { Others } from '../explorer/useOthers'
import { newReplies, percent, played } from '../explorer/words'
import type { Openings, Position } from '../openings/api'
import { importLines } from './api'
import type { Choice, Gap, Overview, SavedMoves, Slip, Suggestion, SuggestedLine, Visit } from './api'
import { importNote } from './changes'
import type { Saved } from './useSaved'

const FIRST = 5
const count = (number: number, one: string) => `${number} ${one}${number === 1 ? '' : 's'}`
type Open = (line: string[]) => void

/** How the games went against the lines. */
export function Standing({ overview }: { overview: Overview }) {
  const { games } = overview
  if (!games) return null
  const { total, me = 0, opponent = 0, end = 0, stayed = 0 } = games
  const parts = [
    me && `you left your lines first in ${me}`,
    opponent && `your opponent left them in ${opponent}`,
    end && `they ran out in ${end}`,
    stayed && `${stayed} stayed in them`,
  ].filter(Boolean)
  return (
    <div className="results">
      <p>
        {count(overview.moves, 'move')} in {count(overview.lines, 'line')}.
      </p>
      {total > 0 && (
        <p className="muted">
          Out of {count(total, 'game')}, {parts.join(', ')}.
        </p>
      )}
    </div>
  )
}

interface RepliesProps {
  fen: string
  ply: number
  position: Position | undefined
  covered: { uci: string; san: string }[]
  moves: SavedMoves
  others: Others
  onPlay: (uci: string) => void
}

/** The opponent's moves here, from games and from the lines, with the user's answers. Common
 * ones of other players go last, so rows never move when Lichess answers. */
export function Replies({ fen, ply, position, covered, moves, others, onPlay }: RepliesProps) {
  const met = (position?.moves ?? []).map(({ uci, san, games }) => ({ uci, san, games }))
  const unmet = covered.filter(({ uci }) => !met.some((move) => move.uci === uci))
  const rows = [...met, ...unmet.map(({ uci, san }) => ({ uci, san, games: 0 }))]
  const { answer, players } = others
  if (answer) {
    const more = newReplies(answer.moves, answer.games, rows.map(({ uci }) => uci))
    rows.push(...more.map(({ uci, san }) => ({ uci, san, games: 0 })))
  }
  const share = (uci: string) => {
    const move = answer?.moves.find((other) => other.uci === uci)
    return move && answer ? percent(played(move), answer.games) : answer ? '–' : ''
  }
  // At the start, the list of common replies has the switch.
  const choice = ply > 1 && <OthersSwitch others={others} invite="See what masters play here" />
  if (!rows.length && !players) return choice ? <section>{choice}</section> : null
  return (
    <section>
      <h2>What they play</h2>
      {choice}
      <OthersNote others={others} />
      <div className={players ? 'played replies with-others' : 'played replies'}>
        <div className="played-row headings">
          <span>Move</span>
          <span>{players ? 'Yours' : 'Games'}</span>
          {players && <span>{players === 'masters' ? 'Masters' : 'Like you'}</span>}
          <span>Your answer</span>
        </div>
        {rows.map(({ uci, san, games }) => {
          const after = positionOf(describeLine(fen, [uci])[0]?.fen ?? fen)
          const answer = moves[after]
          return (
            <button key={uci} type="button" className="played-row" onClick={() => onPlay(uci)}>
              <span>
                <small>{moveNumber(ply)}</small>
                {san}
              </span>
              <span>{games}</span>
              {players && <span>{share(uci)}</span>}
              <span className={answer ? undefined : 'muted'}>
                {answer ? sanOf(after, answer) : 'None yet'}
              </span>
            </button>
          )
        })}
      </div>
    </section>
  )
}

function ShowAll({ size, shown, onAll }: { size: number; shown: number; onAll: () => void }) {
  if (size <= shown) return null
  return (
    <button type="button" className="show-all" onClick={onAll}>
      Show all {size}
    </button>
  )
}

/** Opens the newest game at the move. */
function Newest({ visits: [[id, ply]] }: { visits: Visit[] }) {
  return (
    <a className="newest" href={`#/games/${id}/${ply}`} title="Open the newest game at this move">
      Review
    </a>
  )
}

export function GapList({ gaps, onOpen }: { gaps: Gap[]; onOpen: Open }) {
  const [all, setAll] = useState(false)
  const often = gaps.filter(({ games }) => games > 1)
  const once = gaps.length - often.length
  if (!gaps.length) return null
  return (
    <section>
      <h2>Replies you have no answer for</h2>
      {(all ? often : often.slice(0, FIRST)).map(({ line, name, games, ends, visits }) => (
        <div key={line.join()} className="linked-row">
          <button type="button" className="opening-row" onClick={() => onOpen(line)}>
            <span>{lastMoves(line)}</span>
            <small>{name ?? 'Unnamed opening'}</small>
            <small>{ends ? `Line ends, ${count(games, 'game')}` : count(games, 'game')}</small>
          </button>
          <Newest visits={visits} />
        </div>
      ))}
      {!all && <ShowAll size={often.length} shown={FIRST} onAll={() => setAll(true)} />}
      {once > 0 && (
        <p className="muted once">
          {often.length ? `${once} more came up only once.` : `${once} came up, each only once.`}
        </p>
      )}
    </section>
  )
}

export function SlipList({ slips, onOpen }: { slips: Slip[]; onOpen: Open }) {
  const [all, setAll] = useState(false)
  if (!slips.length) return null
  return (
    <section>
      <h2>Where you played something else</h2>
      {(all ? slips : slips.slice(0, FIRST)).map(({ line, san, name, played, games, visits }) => (
        <div key={line.join()} className="linked-row">
          <button type="button" className="opening-row" onClick={() => onOpen(line)}>
            <span>
              {moveNumber(line.length + 1)}
              {played.slice(0, 3).map((move) => move.san).join(', ')}
              {played.length > 3 && ` and ${played.length - 3} more`} instead of {san}
            </span>
            <small>{name ?? (line.length ? 'Unnamed opening' : 'Your first move')}</small>
            <small>{count(games, 'game')}</small>
          </button>
          <Newest visits={visits} />
        </div>
      ))}
      {!all && <ShowAll size={slips.length} shown={FIRST} onAll={() => setAll(true)} />}
    </section>
  )
}

const OUTCOMES = { won: 'Won', lost: 'Lost', draw: 'Draw' }

/** Games that left the lines at this position. Each opens at that move. */
export function GamesLeft({ data, visits }: { data: Openings; visits: Visit[] }) {
  const [size, setSize] = useState(FIRST)
  return (
    <section>
      <h2>Games that left your lines here</h2>
      {visits.slice(0, size).map(([id, ply, san]) => {
        const game = data.games[id]
        if (!game) return null // the two lists were loaded at different moments
        return (
          <a key={id} className="game-here" href={`#/games/${id}/${ply}`}>
            <span>{game.opponent ?? 'Unknown'}</span>
            <span>{OUTCOMES[game.outcome]}</span>
            <span>{moveNumber(ply)}{san}</span>
            <small>{shortDate(game.date_played)}</small>
          </a>
        )
      })}
      {visits.length > size && (
        <button type="button" className="show-all" onClick={() => setSize(size + 20)}>Show more</button>
      )}
    </section>
  )
}

export function YourOpenings({ openings, onOpen }: { openings: Overview['openings']; onOpen: Open }) {
  if (!openings.length) return null
  return (
    <section>
      <h2>Your openings</h2>
      {openings.map(({ name, line, moves }) => (
        <button key={name} type="button" className="opening-row single" onClick={() => onOpen(line)}>
          <span>{name}</span>
          <small>{count(moves, 'move')}</small>
        </button>
      ))}
    </section>
  )
}

/** What a few lines add to the saved moves. */
function choicesOf(lines: SuggestedLine[], color: Color, moves: SavedMoves): Choice[] {
  const plies = lines.flatMap(({ line }) => myPlies(describeLine(START, line), color))
  const added = new Map(plies.filter(({ position }) => !moves[position]).map((ply) => [ply.position, ply.move]))
  return [...added].map(([position, move]) => ({ position, move }))
}

interface SuggestionsProps {
  suggestions: Suggestion[]
  color: Color
  /** Whether nothing is saved for this color yet. */
  empty: boolean
  saved: Saved
  onOpen: Open
}

/** Lines the user already plays. Nothing is saved until they add it. */
export function Suggestions({ suggestions, color, empty, saved, onOpen }: SuggestionsProps) {
  const [open, setOpen] = useState('')
  if (!suggestions.length || !saved.moves) return null
  const moves = saved.moves
  const add = (lines: SuggestedLine[], name: string) => {
    const choices = choicesOf(lines, color, moves)
    saved.save(choices, `Added ${count(choices.length, 'move')} to ${name}.`)
  }
  return (
    <section>
      <h2>{empty ? 'Start from what you already play' : 'More from your games'}</h2>
      <p className="muted">
        Your most played moves, 3 games or more, that Stockfish has nothing against. Click a line to
        look at it first.
      </p>
      {suggestions.map(({ name, new: size, lines }) => (
        <div key={name} className="suggestion">
          <div className="suggestion-top">
            <button
              type="button"
              className="opening-row"
              aria-expanded={open === name}
              onClick={() => setOpen(open === name ? '' : name)}
            >
              <span>{name}</span>
              <small>{count(size, 'move')} in {count(lines.length, 'line')}</small>
              <small>{open === name ? 'Hide lines' : 'Show lines'}</small>
            </button>
            <button type="button" aria-label={`Add ${name}`} onClick={() => add(lines, name)}>
              {lines.length > 1 ? 'Add all' : 'Add'}
            </button>
          </div>
          {open === name && lines.map((line) => (
            <div key={line.line.join()} className="suggestion-line">
              <button type="button" className="opening-row" onClick={() => onOpen(line.line)}>
                <span>{lastMoves(line.line, Infinity)}</span>
                <small>{count(line.games, 'game')}</small>
              </button>
              {lines.length > 1 && (
                <button
                  type="button"
                  aria-label={`Add ${lastMoves(line.line, Infinity)}`}
                  onClick={() => add([line], name)}
                >
                  Add
                </button>
              )}
            </div>
          ))}
        </div>
      ))}
    </section>
  )
}

/** Saved moves that no line reaches, after a move before them was changed. */
export function Aside({ positions, saved }: { positions: string[]; saved: Saved }) {
  if (!positions.length) return null
  const one = positions.length === 1
  const gone = positions.map((position) => ({ position, move: null }))
  return (
    <section>
      <h2>Set aside</h2>
      <p className="muted">
        {count(positions.length, 'saved move')} {one ? "isn't" : "aren't"} on any of your lines now,
        because you changed or removed a move before {one ? 'it' : 'them'}. {one ? 'It comes' : 'They come'} back
        if your lines lead there again.
      </p>
      <button type="button" onClick={() => saved.save(gone, `Removed ${count(gone.length, 'move')}.`)}>
        Remove {one ? 'it' : 'them'}
      </button>
    </section>
  )
}

export function PgnTools({ color, moves, saved }: { color: Color; moves: number; saved: Saved }) {
  const [open, setOpen] = useState(false)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    const result = await saved.change(() => importLines(color, text), importNote)
    setBusy(false)
    if (result) setText('')
  }

  return (
    <section>
      <h2>PGN</h2>
      <div className="pgn-tools">
        <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}>Import lines</button>
        {moves > 0 && (
          <a className="button" href={`/api/repertoire/pgn?color=${color}`} download>
            Export {count(moves, 'move')}
          </a>
        )}
      </div>
      {open && (
        <form onSubmit={submit}>
          <textarea
            rows={6}
            aria-label="PGN"
            placeholder="Paste a PGN with your lines. Variations count too."
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
          <p className="muted">
            Added to your moves as {color === 'white' ? 'White' : 'Black'}. Moves you already chose stay.
          </p>
          <button type="submit" disabled={busy || !text.trim()}>Import</button>
        </form>
      )}
    </section>
  )
}
