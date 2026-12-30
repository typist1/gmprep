import { Check } from 'lucide-react'
import type { EngineLine } from '../../api'
import { Line } from '../../components/Line'
import { evalText } from '../../lib/evals'
import { describeLine } from '../../lib/tree'
import { clarityNote, consequence, severity, tacticNote } from '../../lib/words'
import type { Puzzle, PuzzleAnswer } from './api'
import type { Tried } from './Solving'

/** The result, the best moves, and what went wrong in the game. */
export function Answer({
  puzzle, answer, path, tried, missed, onPlay,
}: {
  puzzle: Puzzle
  answer: PuzzleAnswer
  /** The right moves before the last one, with the replies. */
  path: string[]
  tried: Tried | null
  missed: EngineLine | null
  onPlay: (moves: string[]) => void
}) {
  const { move } = answer
  const fen = puzzle.fen_before
  const top = move.top_moves ?? []
  const bestSan = top.length ? describeLine(fen, [top[0].move])[0].san : ''
  const found = tried?.judgement
  const before = describeLine(fen, path)
  const mine = before.filter((_, index) => index % 2 === 0).map(({ san }) => san)
  const reached = before.at(-1)?.fen ?? fen
  const missedSan = missed && describeLine(reached, [missed.move])[0].san
  const [missedTactic, allowed] = [tacticNote(move, 'missed'), tacticNote(move, 'allowed')]
  return (
    <div className="verdict" role="status">
      {found && path.length > 0 ? (
        <>
          <h1 className="solved">
            <Check size={20} aria-hidden="true" />
            {mine.join(', ')}, then {tried.san}
          </h1>
          <p className="muted">You found the whole line.</p>
        </>
      ) : missed ? (
        <>
          <h1>{missedSan} is the best move</h1>
          <p className="muted">
            You had {mine.join(' and ')}, and this is what comes next. You'll get another go at this
            one.
          </p>
          <h2>The next move</h2>
          <Line
            fen={reached}
            moves={missed.line}
            score={evalText(missed)}
            best
            orientation={puzzle.color}
            onPlay={(moves) => onPlay([...path, ...moves])}
          />
        </>
      ) : found ? (
        <>
          <h1 className="solved">
            <Check size={20} aria-hidden="true" />
            {tried.san} {found.is_best ? 'is the best move' : 'works'}
          </h1>
          <p className="muted">
            {found.is_best ? 'You found it.' : `Just about as good as ${bestSan}, the top choice.`}
          </p>
        </>
      ) : (
        <>
          <h1>{bestSan} is the best move</h1>
          <p className="muted">You'll get another go at this one.</p>
        </>
      )}
      <h2>{path.length ? 'Best first moves' : 'Best moves'}</h2>
      {top
        .filter((line) => line.move !== move.uci)
        .map((line) => (
          <Line
            key={line.move}
            fen={fen}
            moves={line.line}
            score={evalText(line)}
            best
            orientation={puzzle.color}
            onPlay={onPlay}
          />
        ))}
      {missedTactic && <p className="muted afterword">{missedTactic}</p>}
      <h2>What you played in the game</h2>
      <Line
        fen={fen}
        moves={[move.uci, ...(move.punishing_line ?? []).slice(0, 5)]}
        score={evalText({ cp: move.cp_after, mate: move.mate_after })}
        label={move.label}
        orientation={puzzle.color}
        onPlay={onPlay}
      />
      {allowed && <p className="muted afterword">{allowed}</p>}
      {move.label && move.label !== 'good' && (
        <p className="muted afterword">
          That was {severity(move.label, move.win_lost ?? 0)}. {consequence(move, true)} {clarityNote(move)}
        </p>
      )}
    </div>
  )
}
