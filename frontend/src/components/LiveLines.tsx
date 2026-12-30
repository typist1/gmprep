import type { Color, LiveEval } from '../api'
import { Line } from './Line'
import { evalText } from '../lib/evals'

interface Props {
  live: { result: LiveEval | null; error: string }
  fen: string
  orientation: Color
  onPlay: (moves: string[]) => void
}

/** What live Stockfish thinks of the position on the board. */
export function LiveLines({ live: { result, error }, fen, orientation, onPlay }: Props) {
  return (
    <>
      <h2>Stockfish{result?.depth ? `, depth ${result.depth}` : ''}</h2>
      {error && <p className="error">{error}</p>}
      {!error && !result && <p className="muted">Thinking</p>}
      {result?.lines.length === 0 && (
        <p className="muted">{result.mate === 0 ? 'Checkmate.' : 'Stalemate.'}</p>
      )}
      {result?.lines.map((line) => (
        <Line
          key={line.move}
          fen={fen}
          moves={line.line}
          score={evalText(line)}
          orientation={orientation}
          onPlay={onPlay}
        />
      ))}
    </>
  )
}
