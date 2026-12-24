import type { Color, Judgement, LiveEval, ReviewGame, ReviewMove } from '../api'
import { outcome } from '../format'
import { evalText } from './evals'
import { Line } from './Line'
import { describeLine } from './tree'
import type { Tree } from './tree'
import { consequence, praise, severity, whyNot } from './words'

/** Finding a better move than the one at `ply`. */
export interface Challenge {
  ply: number
  /** The move being checked or judged. Null while waiting for one. */
  tried: { san: string; uci: string; fen: string; judgement: Judgement | null } | null
  /** Set once a good move was found, which is then on the board. */
  solved: boolean
  error: string
}

interface Props {
  game: ReviewGame
  tree: Tree
  at: number
  orientation: Color
  live: { result: LiveEval | null; error: string } | null
  challenge: Challenge | null
  revealed: boolean
  onReveal: (ply: number) => void
  onChallenge: (ply: number) => void
  onRetry: () => void
  onPlay: (from: number, moves: string[]) => void
}

export function MovePanel(props: Props) {
  const { game, tree, at, orientation, live, challenge, onPlay } = props
  const node = tree[at]
  return (
    <div className="verdict">
      {challenge ? (
        <Solve {...props} challenge={challenge} />
      ) : node.ply === 0 ? (
        <Summary game={game} />
      ) : node.inGame ? (
        <GameMove {...props} move={game.moves[at - 1]} />
      ) : (
        <h1>
          {Math.ceil(node.ply / 2)}
          {node.ply % 2 ? '. ' : '... '}
          {node.san}
        </h1>
      )}
      {live && (
        <>
          <h2>Stockfish{live.result?.depth ? `, depth ${live.result.depth}` : ''}</h2>
          {live.error && <p className="error">{live.error}</p>}
          {!live.error && !live.result && <p className="muted">Thinking</p>}
          {live.result?.lines.length === 0 && (
            <p className="muted">{live.result.mate === 0 ? 'Checkmate.' : 'Stalemate.'}</p>
          )}
          {live.result?.lines.map((line) => (
            <Line
              key={line.move}
              fen={node.fen}
              moves={line.line}
              score={evalText(line)}
              orientation={orientation}
              onPlay={(moves) => onPlay(at, moves)}
            />
          ))}
        </>
      )}
    </div>
  )
}

function Summary({ game }: { game: ReviewGame }) {
  const accuracy = game.color === 'white' ? game.white_accuracy : game.black_accuracy
  const ended = game.ended && game.ended !== 'draw' ? ` (${game.ended})` : ''
  return (
    <>
      <h1>
        {outcome(game)}
        {ended}
      </h1>
      <p className="muted">{game.opening_name ?? game.opening_code ?? 'Unknown opening'}</p>
      {accuracy !== null && <p className="muted">Your accuracy was {Math.round(accuracy)}%.</p>}
      {game.status === 'pending' && <p className="muted">This game is still being analyzed.</p>}
      {game.status === 'failed' && (
        <p className="error">Analysis failed on this game. You can still step through it.</p>
      )}
    </>
  )
}

/** "a big blunder", with the last word in its color. */
function Grade({ move }: { move: ReviewMove }) {
  if (!move.label || move.label === 'good') return null
  const words = severity(move.label, move.win_lost ?? 0).split(' ')
  return (
    <>
      {words.slice(0, -1).join(' ')} <span className={`text-${move.label}`}>{words.at(-1)}</span>
    </>
  )
}

/** The better moves, and what was wrong with the one that was played. */
function Answers({
  tree, orientation, move, onPlay,
}: Pick<Props, 'tree' | 'orientation' | 'onPlay'> & { move: ReviewMove }) {
  const before = move.ply - 1
  // The second-best move can be the one that was played.
  const better = move.top_moves?.filter((top) => top.move !== move.uci) ?? []
  return (
    <>
      <h2>Better moves</h2>
      {better.map((top) => (
        <Line
          key={top.move}
          fen={tree[before].fen}
          moves={top.line}
          score={evalText(top)}
          best
          orientation={orientation}
          onPlay={(moves) => onPlay(before, moves)}
        />
      ))}
      {!!move.punishing_line?.length && (
        <>
          <h2>How {move.san} gets punished</h2>
          <Line
            fen={tree[move.ply].fen}
            moves={move.punishing_line}
            score={evalText({ cp: move.cp_after, mate: move.mate_after })}
            orientation={orientation}
            onPlay={(moves) => onPlay(move.ply, moves)}
          />
        </>
      )}
    </>
  )
}

function Solve({
  game, tree, orientation, challenge, onReveal, onRetry, onPlay,
}: Props & { challenge: Challenge }) {
  const move = game.moves[challenge.ply - 1]
  const { tried, solved, error } = challenge
  const judgement = tried?.judgement

  if (solved && tried && judgement) {
    const best = describeLine(tree[move.ply - 1].fen, [move.top_moves![0].move])[0]
    return (
      <div role="status">
        <h1>
          <span className="text-best">{tried.san}</span>{' '}
          {judgement.is_best ? 'is the best move' : 'works'}
        </h1>
        <p className="muted">
          {judgement.is_best ? 'You found it.' : `Just about as good as ${best.san}, the top choice.`}
        </p>
        <Answers tree={tree} orientation={orientation} move={move} onPlay={onPlay} />
      </div>
    )
  }

  if (tried && judgement) {
    const reply = describeLine(tried.fen, judgement.reply.slice(0, 1))[0]
    return (
      <div role="status">
        <h1>{tried.san} isn't it</h1>
        <p className="muted">
          {whyNot(judgement)}
          {reply && ` Your opponent replies ${reply.san}.`}
        </p>
        <div className="actions">
          <button type="button" className="go" onClick={onRetry} autoFocus>
            Try again
          </button>
          <button type="button" onClick={() => onReveal(move.ply)}>
            Show answer
          </button>
        </div>
      </div>
    )
  }

  return (
    <>
      <h1>Find a better move</h1>
      <p className="muted">
        You played {move.san} here, <Grade move={move} />. Play your move on the board.
      </p>
      {error && <p className="error" role="alert">{error}</p>}
      {tried ? (
        <p className="muted" role="status">Checking {tried.san}</p>
      ) : (
        <div className="actions">
          <button type="button" onClick={() => onReveal(move.ply)}>
            Show answer
          </button>
        </div>
      )}
    </>
  )
}

function GameMove({
  game, tree, at, orientation, move, live, revealed, onReveal, onChallenge, onPlay,
}: Props & { move: ReviewMove }) {
  if (move.label === null || move.win_before === null || move.win_after === null) {
    return (
      <>
        <h1>{move.san}</h1>
        <p className="muted">Not analyzed yet.</p>
      </>
    )
  }
  const mine = move.color === game.color
  const bad = move.label !== 'good'
  const better = move.best_move !== null && move.best_move !== move.uci

  return (
    <>
      <h1>
        {move.san}
        {bad && (
          <>
            {' is '}
            <Grade move={move} />
          </>
        )}
      </h1>
      <p className="muted">{bad ? consequence(move, mine) : praise(move)}</p>

      {mine && bad && !revealed && !move.top_moves && (
        <p className="muted">Better moves show up here after the deeper check.</p>
      )}
      {mine && bad && !revealed && move.top_moves && (
        <div className="actions">
          <button type="button" onClick={() => onChallenge(at)}>
            Find a better move
          </button>
          <button type="button" onClick={() => onReveal(at)}>
            Show answer
          </button>
        </div>
      )}
      {mine && bad && revealed && move.top_moves && !live && (
        <Answers tree={tree} orientation={orientation} move={move} onPlay={onPlay} />
      )}
      {!(mine && bad) && better && !live && (
        <>
          <h2>Stockfish's choice</h2>
          <Line
            fen={tree[at - 1].fen}
            moves={[move.best_move!]}
            score={evalText({ cp: move.cp_before, mate: move.mate_before })}
            best
            orientation={orientation}
            onPlay={(moves) => onPlay(at - 1, moves)}
          />
        </>
      )}
    </>
  )
}
