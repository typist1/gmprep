import type { Puzzle, PuzzleAnswer } from '../puzzles/api'
import { MoveNote } from './MoveNote'
import { useNotes } from './useNotes'

/** The note on a puzzle's mistake. Only for after the answer, since it can give it away. */
export function PuzzleNote({
  puzzle, answer, onPlay,
}: {
  puzzle: Puzzle
  answer: PuzzleAnswer
  onPlay: (moves: string[]) => void
}) {
  const book = useNotes(answer.game_id)
  return (
    <MoveNote
      book={book}
      ply={answer.move.ply}
      ask="Why did you play it?"
      fen={puzzle.fen_before}
      orientation={puzzle.color}
      onPlay={onPlay}
    />
  )
}
