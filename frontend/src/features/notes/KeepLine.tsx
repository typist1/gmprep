import { BookmarkPlus } from 'lucide-react'
import type { Color } from '../../api'
import { moveNumber } from '../../lib/walk'
import type { Tree } from '../../lib/tree'
import { LONGEST_LINE } from './api'
import { lineAt } from './lines'
import { NoteProblem } from './MoveNote'
import type { GameNotes } from './useNotes'
import './notes.css'

/** Keeps the line on the board with the note on the move it's about. */
export function KeepLine({
  book, tree, at, color, onGo,
}: {
  book: GameNotes
  tree: Tree
  at: number
  color: Color
  onGo: (ply: number) => void
}) {
  const { ply, line } = lineAt(tree, at, color)
  if (!book.loaded || line.length > LONGEST_LINE) return null
  const note = book.notes[ply] ?? { text: '', line: [] }
  if (note.line.slice(0, line.length).join() === line.join()) {
    return (
      <div className="my-note">
        <p className="hint kept">
          Kept with{' '}
          <button type="button" className="line-move" onClick={() => onGo(ply)}>
            {moveNumber(ply)}
            {tree[ply].san}
          </button>
        </p>
        <NoteProblem book={book} />
      </div>
    )
  }
  function keep() {
    book.change(ply, { ...note, line })
    book.flush()
  }
  return (
    <div className="my-note">
      <button
        type="button"
        className="add-note"
        onClick={keep}
        title={`Goes with your note on ${moveNumber(ply)}${tree[ply].san}`}
      >
        <BookmarkPlus size={16} aria-hidden="true" />
        {note.line.length ? 'Keep this line instead' : 'Keep this line'}
      </button>
    </div>
  )
}
