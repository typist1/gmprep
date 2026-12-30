import { useState } from 'react'
import type { ReactNode } from 'react'
import { ChevronRight } from 'lucide-react'
import { Line } from '../../components/Line'
import { lastMoves, sanOf } from '../../lib/choices'
import { evalText } from '../../lib/evals'
import { shortDate } from '../../lib/format'
import { SYMBOLS } from '../../lib/labels'
import { describeLine } from '../../lib/tree'
import { moveNumber, positionOf } from '../../lib/walk'
import type { Walk } from '../openings/useWalk'
import type { SavedMoves } from '../repertoire/api'
import type { Prep, PrepPosition, TacticKind, TheirMistake } from './api'
import { count, inWords, odds, often, plan, reason, tacticText, tally } from './words'

const FIRST = 5
const OUTCOMES = { won: 'Won', lost: 'Lost', draw: 'Draw' }
type Open = (line: string[]) => void

/** The bad moves they repeat, the ones most worth playing for first. */
export function Exploits({ data, busy, onOpen }: { data: Prep; busy: boolean; onOpen: Open }) {
  const [all, setAll] = useState(false)
  const { exploits: rows, tactics, opponent } = data
  let none = 'No bad move that they repeat. The ones from single games are further down.'
  if (busy) none = 'Nothing yet. Their games are still being checked.'
  else if (!opponent.checked) none = "Their games aren't checked yet."
  else if (!tactics.mistakes.length) none = 'No bad move that they repeat in these games.'
  return (
    <section>
      <h2>Where they go wrong</h2>
      {rows.length === 0 && <p className="muted">{none}</p>}
      {(all ? rows : rows.slice(0, FIRST)).map((row) => (
        <button key={row.line.join()} type="button" className="opening-row" onClick={() => onOpen(row.line)}>
          <span>
            {inWords(row.line)} <b className={`text-${row.label}`}>{SYMBOLS[row.label]}</b>
          </span>
          <small className="why">{often(row)}. {tacticText(row, 'allowed')}</small>
          <small className="why">{plan(row)}</small>
        </button>
      ))}
      {!all && rows.length > FIRST && (
        <button type="button" className="show-all" onClick={() => setAll(true)}>
          Show all {rows.length}
        </button>
      )}
    </section>
  )
}

/** On the board: their bad move was just played, and this is what to do about it. */
export function Punish({ mistake, walk }: { mistake: TheirMistake; walk: Walk }) {
  const { fen, side, play } = walk
  const { san, label, punish, cp, mate } = mistake
  const [allowed, missed] = [tacticText(mistake, 'allowed'), tacticText(mistake, 'missed')]
  return (
    <section>
      <h2>
        {san} <b className={`text-${label}`}>{SYMBOLS[label]}</b> How to punish it
      </h2>
      <p>{mistake.games === 1 ? 'From a single game' : often(mistake)}. {allowed}</p>
      {punish.length > 0 && (
        <Line fen={fen} moves={punish} score={evalText({ cp, mate })} best orientation={side} onPlay={play} />
      )}
      {missed && <p className="muted">{missed}</p>}
    </section>
  )
}

/** Their mistakes in single games, and which of them were tactics they missed or allowed. */
export function TheirTactics({ tactics, onOpen }: { tactics: Prep['tactics']; onOpen: Open }) {
  if (!tactics.checked) return null
  return (
    <section>
      <h2>Mistakes in their newest games</h2>
      <p>
        A mistake or blunder by move 15 in {tactics.with_mistake} of their newest {count(tactics.checked, 'game')} here.
      </p>
      {tactics.mistakes.length > 0 && (
        <details className="tactic-kind">
          <summary>
            <ChevronRight size={18} aria-hidden="true" />
            <span>All of them</span>
            <small>{count(tactics.mistakes.length, 'move')}</small>
          </summary>
          {tactics.mistakes.map(({ line, label, name }) => (
            <MistakeRow key={line.join()} line={line} label={label} onOpen={onOpen}>
              <small className="why">{name ?? 'Unnamed opening'}</small>
            </MistakeRow>
          ))}
        </details>
      )}
      {tactics.kinds.map((kind) => <Kind key={kind.name} kind={kind} onOpen={onOpen} />)}
      {tactics.kinds.length > 0 && (
        <p className="hint">Some kinds come up more in everyone's games, so a high count isn't a weakness by itself.</p>
      )}
    </section>
  )
}

function Kind({ kind: { name, missed, allowed, examples }, onOpen }: { kind: TacticKind; onOpen: Open }) {
  return (
    <details className="tactic-kind">
      <summary>
        <ChevronRight size={18} aria-hidden="true" />
        <span>{name}</span>
        <small>{missed} missed, {allowed} allowed</small>
      </summary>
      {examples.map(({ line, side, label }) => (
        <MistakeRow key={side + line.join()} line={line} label={label} onOpen={onOpen}>
          <small className="why">{side === 'missed' ? 'Missed' : 'Allowed'}</small>
        </MistakeRow>
      ))}
    </details>
  )
}

interface MistakeRowProps {
  line: string[]
  label: TheirMistake['label']
  onOpen: Open
  children?: ReactNode
}

function MistakeRow({ line, label, onOpen, children }: MistakeRowProps) {
  return (
    <button type="button" className="opening-row" onClick={() => onOpen(line)}>
      <span>
        {lastMoves(line)} <b className={`text-${label}`}>{SYMBOLS[label]}</b>
      </span>
      {children}
    </button>
  )
}

/** The one line to look at if there's only a minute. */
export function Likely({ likely, onOpen }: { likely: Prep['likely']; onOpen: Open }) {
  if (!likely) return null
  return (
    <section>
      <h2>Most likely start</h2>
      <button type="button" className="opening-row" onClick={() => onOpen(likely.line)}>
        <span>{inWords(likely.line)}</span>
        <small>With your saved or usual moves. Seen in {count(likely.games, 'game')} of theirs.</small>
      </button>
    </section>
  )
}

export function PrepareList({ data, onOpen }: { data: Prep; onOpen: Open }) {
  const { prepare: rows, likely } = data
  const [all, setAll] = useState(false)
  return (
    <section>
      <h2>What to get ready</h2>
      {rows.length === 0 && (
        <p className="muted">
          {likely
            ? 'Nothing stands out. You have a move for everything they play often enough to count on.'
            : 'Too few of their games go the way you play to say.'}
        </p>
      )}
      {(all ? rows : rows.slice(0, FIRST)).map((row) => (
        <button key={row.line.join()} type="button" className="opening-row" onClick={() => onOpen(row.line)}>
          <span>{lastMoves(row.line)}</span>
          <small>{row.name ?? 'Unnamed opening'}</small>
          <small>{odds(row.chance)}</small>
          <small className="why">{reason(row)}</small>
        </button>
      ))}
      {!all && rows.length > FIRST && (
        <button type="button" className="show-all" onClick={() => setAll(true)}>
          Show all {rows.length}
        </button>
      )}
    </section>
  )
}

export function Changes({ changes, onOpen }: { changes: Prep['changes']; onOpen: Open }) {
  if (!changes.length) return null
  return (
    <section>
      <h2>New lately</h2>
      {changes.map(({ line, time_class, times, recent, before, older }) => (
        <button key={line.join() + time_class} type="button" className="opening-row" onClick={() => onOpen(line)}>
          <span>{lastMoves(line)}</span>
          <small>
            {times} of their last {recent} {time_class} games here, {before} of the {older} before
          </small>
        </button>
      ))}
    </section>
  )
}

/** The user's own games against them. */
export function Meetings({ met }: { met: Prep['met'] }) {
  if (!met.length) return null
  return (
    <section>
      <h2>Your games against them</h2>
      {met.map(({ id, color, outcome, opening_name, date_played }) => (
        <a key={id} className="game-here met" href={`#/games/${id}`}>
          <span>{opening_name ?? 'Unknown opening'}</span>
          <span>{OUTCOMES[outcome]}</span>
          <small>as {color === 'white' ? 'White' : 'Black'}</small>
          <small>{shortDate(date_played)}</small>
        </a>
      ))}
    </section>
  )
}

export function TheirOpenings({ openings, onOpen }: { openings: Prep['openings']; onOpen: Open }) {
  const [all, setAll] = useState(false)
  if (!openings.length) return null
  const marked = openings.some((row) => row.stands_out)
  return (
    <section>
      <h2>Their openings</h2>
      {!marked && (
        <p className="muted">No opening clearly goes better or worse for them than the ratings suggest.</p>
      )}
      {(all ? openings : openings.slice(0, FIRST)).map((row) => (
        <button key={row.name} type="button" className="opening-row" onClick={() => onOpen(row.line)}>
          <span>{row.name}</span>
          <small>{tally(row)}</small>
          {row.checked > 0 && <small>Mistake in {row.with_mistake} of {row.checked}</small>}
          {row.stands_out && <small>{row.stands_out === 'worse' ? 'Worse' : 'Better'} than their rating</small>}
        </button>
      ))}
      {!all && openings.length > FIRST && (
        <button type="button" className="show-all" onClick={() => setAll(true)}>
          Show all {openings.length} openings
        </button>
      )}
    </section>
  )
}

export function OnTime({ rows }: { rows: Prep['on_time'] }) {
  if (!rows.length) return null
  return (
    <section>
      <h2>Their clock</h2>
      {rows.map(({ time_class, lost, on_time }) => (
        <p key={time_class}>
          {on_time} of their {lost} {time_class} losses were on time.
        </p>
      ))}
    </section>
  )
}

interface MovesHereProps {
  data: Prep
  position: PrepPosition
  walk: Walk
  saved: SavedMoves
}

/** Their bad move here, if it is one. */
function mistakeAfter(data: Prep, fen: string, uci: string): TheirMistake | undefined {
  const after = describeLine(fen, [uci])[0]?.fen
  const found = after ? data.after_mistake[positionOf(after)] : undefined
  return found?.line.at(-1) === uci ? found : undefined
}

/** Their moves with the user's answers, or what they were up against with the user's own games. */
export function MovesHere({ data, position, walk, saved }: MovesHereProps) {
  const { myTurn, fen, at, play } = walk
  const rows = position.moves
    .filter(({ games }) => myTurn || games > 0)
    .toSorted((a, b) => b.games - a.games || b.mine - a.mine)
  return (
    <section>
      <h2>{myTurn ? 'What they were up against' : 'What they play'}</h2>
      <div className="played prep">
        <div className="played-row headings">
          <span>Move</span>
          <span title="Their games">Games</span>
          <span title="They won">Won</span>
          <span title="They lost">Lost</span>
          <span>Draw</span>
          <span title={myTurn ? 'Your games with this move' : 'Your saved move, or the one you usually play'}>
            {myTurn ? 'Yours' : 'Answer'}
          </span>
        </div>
        {rows.map(({ uci, san, games, won, lost, draw, mine, label: own }) => {
          const label = myTurn ? own : mistakeAfter(data, fen, uci)?.label
          return (
            <button key={uci} type="button" className="played-row" onClick={() => play([uci])}>
              <span>
                <small>{moveNumber(at + 1)}</small>
                {san}
                {label && label !== 'good' && <b className={`text-${label}`}> {SYMBOLS[label]}</b>}
              </span>
              <span>{games}</span>
              <span>{won}</span>
              <span>{lost}</span>
              <span>{draw}</span>
              {myTurn ? <span>{mine}</span> : <Answer data={data} saved={saved} fen={fen} uci={uci} />}
            </button>
          )
        })}
      </div>
    </section>
  )
}

function Answer({ data, saved, fen, uci }: { data: Prep; saved: SavedMoves; fen: string; uci: string }) {
  const after = positionOf(describeLine(fen, [uci])[0]?.fen ?? fen)
  const move = saved[after]
  if (move) return <span>{sanOf(after, move)}</span>
  const usual = data.usual[after]
  if (usual) {
    return <span className="muted" title="You usually play it, but it isn't saved">{sanOf(after, usual)}</span>
  }
  return <span className="muted">None</span>
}

/** Their newest games here, on the site they were played. */
export function NewestGames({ data, position, ply }: { data: Prep; position: PrepPosition; ply: number }) {
  return (
    <section>
      <h2>Their newest games here</h2>
      {position.newest.map((id) => {
        const { url, outcome, rival_rating, time_class, played } = data.games[id]
        return (
          <a key={id} className="game-here theirs" href={`${url}${url.includes('lichess') ? `#${ply}` : ''}`} target="_blank" rel="noreferrer">
            <span>They {outcome === 'draw' ? 'drew' : outcome}</span>
            <small>{rival_rating ? `against ${rival_rating}` : 'Rating unknown'}</small>
            <small>{time_class}</small>
            <small>{shortDate(played)}</small>
          </a>
        )
      })}
    </section>
  )
}
