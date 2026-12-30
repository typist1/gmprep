import type { Color } from '../../api'
import type { PlayedMove } from '../openings/api'
import { Moves } from '../openings/parts'
import { moveNumber } from '../../lib/walk'
import type { Others } from './useOthers'
import { gamesText, percent, played, resultsFor } from './words'
import './explorer.css'

const CHOICES = [
  { players: null, name: 'Your games' },
  { players: 'masters', name: 'Masters' },
  { players: 'similar', name: 'Players like you' },
] as const

/** One quiet line until the user wants to see other players' games. */
export function OthersSwitch({ others, invite }: { others: Others; invite: string }) {
  if (!others.players) {
    return (
      <button
        type="button"
        className="line-move others-invite"
        title="Asks Lichess about the positions you look at"
        onClick={() => others.choose('masters')}
      >
        {invite}
      </button>
    )
  }
  return (
    <div className="switch others-switch" role="group" aria-label="Whose games">
      {CHOICES.map(({ players, name }) => (
        <button
          key={name}
          type="button"
          aria-pressed={others.players === players}
          onClick={() => others.choose(players)}
        >
          {name}
        </button>
      ))}
    </div>
  )
}

/** Error messages can have an address in them, like where to make a token. */
export function Problem({ text }: { text: string }) {
  return (
    <p className="muted" role="status">
      {text.split(/(https:\/\/\S+)/).map((part, index) =>
        index % 2 ? <a key={index} href={part} target="_blank" rel="noreferrer">{part.replace('https://', '')}</a> : part,
      )}
    </p>
  )
}

/** Whose games the numbers are from, or why there are none. */
export function OthersNote({ others: { players, answer, error } }: { others: Others }) {
  if (!players) return null
  if (error) return <Problem text={error} />
  if (!answer) return <p className="muted loading">Asking Lichess</p>
  if (!answer.games) return <p className="muted">{answer.who}: none got here.</p>
  return <p className="muted">{answer.who}: {gamesText(answer.games)}.</p>
}

interface MovesHereProps {
  /** The user's own games here. Empty where they never went. */
  moves: PlayedMove[]
  ply: number
  /** Whether the user is the one to move. */
  mine: boolean
  color: Color
  others: Others
  onPlay: (uci: string) => void
}

/** The moves of the user's games, or what other players do here instead. */
export function MovesHere({ moves, ply, mine, color, others, onPlay }: MovesHereProps) {
  const { answer } = others
  const invite = <OthersSwitch others={others} invite="See what masters play here" />
  if (!others.players) {
    return moves.length ? (
      <Moves moves={moves} ply={ply} mine={mine} onPlay={onPlay}>{invite}</Moves>
    ) : (
      <section>{invite}</section>
    )
  }
  return (
    <section>
      <h2>{others.players === 'masters' ? 'What masters play' : 'What players like you play'}</h2>
      {invite}
      <OthersNote others={others} />
      {!!answer?.moves.length && (
        <div className="played others">
          <div className="played-row headings">
            <span>Move</span>
            <span>Played</span>
            <span>Won</span>
            <span>Lost</span>
            <span>Draw</span>
            <span title="How many of your games had this move">Yours</span>
          </div>
          {answer.moves.map((move) => {
            const results = resultsFor(move, color)
            return (
              <button key={move.uci} type="button" className="played-row" onClick={() => onPlay(move.uci)}>
                <span>
                  <small>{moveNumber(ply)}</small>
                  {move.san}
                </span>
                <span title={gamesText(played(move))}>{percent(played(move), answer.games)}</span>
                {(['won', 'lost', 'draw'] as const).map((name) => (
                  <span key={name} title={results ? undefined : 'Too few games to say'}>
                    {results ? results[name] : '–'}
                  </span>
                ))}
                <span>{moves.find(({ uci }) => uci === move.uci)?.games ?? 0}</span>
              </button>
            )
          })}
        </div>
      )}
    </section>
  )
}
