import { useState } from 'react'
import type { ReactNode } from 'react'
import type { Color } from '../../api'
import { shortDate } from '../../lib/format'
import { evalText } from '../../lib/evals'
import { SYMBOLS } from '../../lib/labels'
import { Line } from '../../components/Line'
import type { LineMove } from '../../lib/tree'
import type { Opening, Openings, PlayedMove, Position, Repeat, Results } from './api'
import { moveNumber, pawns } from '../../lib/walk'

const FIRST = 5
const count = (number: number, one: string, many = `${one}s`) =>
  `${number} ${number === 1 ? one : many}`

function resultText({ games, won, lost, draw }: Results): string {
  return `${count(games, 'game')}: ${won} won, ${lost} lost${draw ? `, ${draw} drawn` : ''}`
}

/** Only analyzed games can say anything about mistakes, so it's out of those. */
function mistakeText({ checked, games_with_mistake }: Results): string {
  if (checked === 0) return 'Not analyzed yet'
  return `Mistake in ${games_with_mistake} of ${checked}`
}

export function Summary({ results }: { results: Results }) {
  const { games, checked, games_with_mistake: bad } = results
  return (
    <div className="results">
      <p>{resultText(results)}.</p>
      <p className="muted">
        {checked === 0
          ? "These aren't analyzed yet, so there are no mistakes to show."
          : `You made a mistake or blunder by move 15 in ${bad} of ${
              checked < games ? `the ${checked} analyzed so far` : checked
            }.`}
      </p>
    </div>
  )
}

/** The moves so far. Clicking one goes back to it. */
export function Path({ steps, at, onGo }: { steps: LineMove[]; at: number; onGo: (at: number) => void }) {
  return (
    <p className="your-line path">
      {steps.map(({ san }, index) => (
        <button
          key={index}
          type="button"
          className="line-move"
          aria-current={index + 1 === at ? 'step' : undefined}
          onClick={() => onGo(index + 1)}
        >
          {index % 2 === 0 && moveNumber(index + 1)}
          {san}
        </button>
      ))}
    </p>
  )
}

/** The ones with the most mistakes come first. */
export function OpeningList({
  openings,
  onOpen,
}: {
  openings: Openings['openings']
  onOpen: (line: string[]) => void
}) {
  const [all, setAll] = useState(false)
  const ranked = openings.toSorted(byMistakes)
  const shown = all ? ranked : ranked.slice(0, FIRST)
  if (!ranked.length) return null
  return (
    <section>
      <h2>Where your mistakes happen</h2>
      {shown.map((opening) => (
        <div key={opening.name}>
          <OpeningRow opening={opening} name={opening.name} onOpen={onOpen} />
          {opening.variations.toSorted(byMistakes).slice(0, all ? undefined : 3).map((variation) => (
            <OpeningRow
              key={variation.name}
              inner
              opening={variation}
              name={variation.name.slice(opening.name.length + 2)}
              onOpen={onOpen}
            />
          ))}
        </div>
      ))}
      {!all && ranked.length > FIRST && (
        <button type="button" className="show-all" onClick={() => setAll(true)}>
          Show all {ranked.length} openings
        </button>
      )}
    </section>
  )
}

const byMistakes = (a: Opening, b: Opening) =>
  b.games_with_mistake - a.games_with_mistake || b.games - a.games

interface OpeningRowProps {
  opening: Opening
  name: string
  inner?: boolean
  onOpen: (line: string[]) => void
}

function OpeningRow({ opening, name, inner, onOpen }: OpeningRowProps) {
  return (
    <button
      type="button"
      className={inner ? 'opening-row inner' : 'opening-row'}
      onClick={() => onOpen(opening.line)}
    >
      <span>{name}</span>
      <small>{resultText(opening)}</small>
      <small>{mistakeText(opening)}</small>
    </button>
  )
}

export function RepeatList({ repeats, onOpen }: { repeats: Repeat[]; onOpen: (line: string[]) => void }) {
  const [all, setAll] = useState(false)
  if (!repeats.length) return null
  const shown = all ? repeats : repeats.slice(0, FIRST)
  return (
    <section>
      <h2>Mistakes you repeat</h2>
      {shown.map(({ name, line, times, games, moves }) => (
        <button
          key={line.join()}
          type="button"
          className="opening-row"
          onClick={() => onOpen(line)}
        >
          <span>
            {moveNumber(line.length + 1)}
            {moves.map(({ san, label }, index) => (
              <span key={san}>
                {index > 0 && ' or '}
                {san} <b className={`text-${label}`}>{SYMBOLS[label]}</b>
              </span>
            ))}
          </span>
          <small>{name ?? 'Unnamed opening'}</small>
          <small>{times === games ? `All ${games} times` : `${times} of ${games} times`}</small>
        </button>
      ))}
      {!all && repeats.length > FIRST && (
        <button type="button" className="show-all" onClick={() => setAll(true)}>
          Show all {repeats.length}
        </button>
      )}
    </section>
  )
}

interface RepeatHereProps {
  position: Position
  fen: string
  orientation: Color
  shown: boolean
  onShow: () => void
  onPlay: (moves: string[]) => void
}

/** What the user keeps doing wrong in this position. The better move waits to be asked for. */
export function RepeatHere({ position, fen, orientation, shown, onShow, onPlay }: RepeatHereProps) {
  const bad = position.moves.filter((move) => move.label && move.label !== 'good')
  const times = bad.reduce((sum, move) => sum + move.games, 0)
  const { better } = position
  if (!better) return null
  return (
    <section>
      {times > 1 && <h2>You keep going wrong here</h2>}
      {bad.map(({ uci, san, label, games, cost }) => (
        <p key={uci}>
          {san} <b className={`text-${label}`}>{SYMBOLS[label!]}</b>{' '}
          {games === 1 ? 'once' : `${games} times`}. It gives away {pawns(cost ?? 0)}.
        </p>
      ))}
      {shown ? (
        <Line
          fen={fen}
          moves={better.line}
          score={evalText(better)}
          best
          orientation={orientation}
          onPlay={onPlay}
        />
      ) : (
        <button type="button" className="show-better" onClick={onShow}>
          {bad.length ? 'Show a better move' : 'Show the best move'}
        </button>
      )}
    </section>
  )
}

interface MovesProps {
  moves: PlayedMove[]
  ply: number
  /** Whether the user is the one to move. */
  mine: boolean
  onPlay: (uci: string) => void
  /** Goes under the heading. */
  children?: ReactNode
}

export function Moves({ moves, ply, mine, onPlay, children }: MovesProps) {
  return (
    <section>
      <h2>{mine ? 'What you played' : 'What they played'}</h2>
      {children}
      <div className={mine ? 'played with-cost' : 'played'}>
        <div className="played-row headings">
          <span>Move</span>
          <span>Games</span>
          <span>Won</span>
          <span>Lost</span>
          <span>Draw</span>
          <span title="Analyzed games where you made a mistake or blunder after this, by move 15">
            Mistake
          </span>
          {mine && <span title="How many pawns the move gives away">Cost</span>}
        </div>
        {moves.map((move) => (
          <button key={move.uci} type="button" className="played-row" onClick={() => onPlay(move.uci)}>
            <span>
              <small>{moveNumber(ply)}</small>
              {move.san}
              {move.label && move.label !== 'good' && (
                <b className={`text-${move.label}`}> {SYMBOLS[move.label]}</b>
              )}
            </span>
            <span>{move.games}</span>
            <span>{move.won}</span>
            <span>{move.lost}</span>
            <span>{move.draw}</span>
            <span title={mistakeText(move)}>
              {move.checked ? `${move.games_with_mistake}/${move.checked}` : '–'}
            </span>
            {mine && (
              <span title={move.cost === null ? 'Not analyzed yet' : undefined}>
                {/* Stockfish's own numbers wobble by about this much. */}
                {move.cost === null ? '–' : move.cost < 0.2 ? '0' : move.cost.toFixed(1)}
              </span>
            )}
          </button>
        ))}
      </div>
    </section>
  )
}

const OUTCOMES = { won: 'Won', lost: 'Lost', draw: 'Draw' }
const PAGE = 10

/** Each one opens at the user's first mistake after this position, or right here. */
export function GamesHere({ data, visits, title }: { data: Openings; visits: Position['visits']; title: string }) {
  const [size, setSize] = useState(PAGE)
  return (
    <section>
      <h2>{title}</h2>
      {visits.slice(0, size).map(([id, ply]) => {
        const game = data.games[id]
        const mistake = game.mistakes.find((move) => move.ply > ply)
        return (
          <a key={id} className="game-here" href={`#/games/${id}/${mistake?.ply ?? ply}`}>
            <span>{game.opponent ?? 'Unknown'}</span>
            <span>{OUTCOMES[game.outcome]}</span>
            <span className={mistake ? undefined : 'muted'}>
              {mistake ? (
                <>
                  {moveNumber(mistake.ply)}
                  {mistake.san} <b className={`text-${mistake.label}`}>{SYMBOLS[mistake.label]}</b>
                </>
              ) : game.checked ? 'No mistake' : 'Waiting'}
            </span>
            <small>{shortDate(game.date_played)}</small>
          </a>
        )
      })}
      {visits.length > size && (
        <button type="button" className="show-all" onClick={() => setSize(size + 20)}>
          Show more
        </button>
      )}
    </section>
  )
}
