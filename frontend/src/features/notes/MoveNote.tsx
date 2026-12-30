import { useState } from 'react'
import { Pencil, StickyNote, Trash2, X } from 'lucide-react'
import type { Color } from '../../api'
import { Line } from '../../components/Line'
import { LONGEST } from './api'
import type { Note } from './api'
import { isEmpty } from './notebook'
import type { GameNotes } from './useNotes'
import './notes.css'

interface Props {
  book: GameNotes
  /** 0 is the whole game. Give this a `key` with it, so nothing is left from another move. */
  ply: number
  /** What the empty box says. */
  ask: string
  /** The position before the move, where a kept line starts. */
  fen: string
  orientation: Color
  /** The note could give away an answer that hasn't been seen. */
  secret?: boolean
  onPlay: (moves: string[]) => void
}

/** The user's note on a move, written right where it shows. */
export function MoveNote({ book, ply, ask, fen, orientation, secret, onPlay }: Props) {
  const [writing, setWriting] = useState(false)
  const [removed, setRemoved] = useState<Note | null>(null)
  const note = book.notes[ply] ?? { text: '', line: [] }
  const change = (next: Partial<Note>) => book.change(ply, { ...note, ...next })

  function remove(next: Partial<Note>) {
    setRemoved(note)
    change(next)
    book.flush()
  }

  if (!book.loaded) return <NoteProblem book={book} />
  if (secret && !isEmpty(note) && !book.written.has(ply)) {
    return <p className="hint my-note">Your note shows with the answer.</p>
  }

  if (writing) {
    return (
      <div className="my-note">
        <textarea
          rows={2}
          maxLength={LONGEST}
          aria-label="Your note"
          placeholder={ask}
          value={note.text}
          autoFocus
          onFocus={({ target }) => target.setSelectionRange(target.value.length, target.value.length)}
          onChange={(event) => change({ text: event.target.value })}
          onKeyDown={(event) => event.key === 'Escape' && setWriting(false)}
          onBlur={({ target }) => {
            book.flush()
            // Going to another window isn't being done writing.
            if (document.activeElement !== target) setWriting(false)
          }}
        />
        {book.problem ? (
          <NoteProblem book={book} />
        ) : (
          <p className="hint">
            {note.text.length > LONGEST - 100
              ? `${LONGEST - note.text.length} characters left`
              : book.unsaved.has(ply) || !book.written.has(ply) ? 'Saves by itself' : 'Saved'}
          </p>
        )}
      </div>
    )
  }

  const write = () => {
    setRemoved(null)
    setWriting(true)
  }
  const undo = removed && (
    <p className="hint">
      Removed.{' '}
      <button
        type="button"
        className="line-move"
        onClick={() => {
          setRemoved(null)
          change(removed)
          book.flush()
        }}
      >
        Undo
      </button>
    </p>
  )

  if (isEmpty(note)) {
    return (
      <div className="my-note">
        <button type="button" className="add-note" onClick={write}>
          <StickyNote size={16} aria-hidden="true" />
          Add a note
        </button>
        {undo}
        <NoteProblem book={book} />
      </div>
    )
  }

  return (
    <section className="my-note">
      <div className="note-top">
        <h2>Your note</h2>
        <button type="button" className="icon" onClick={write} title="Edit note" aria-label="Edit note">
          <Pencil size={16} />
        </button>
        <button type="button" className="icon" onClick={() => remove({ text: '', line: [] })} title="Delete note" aria-label="Delete note">
          <Trash2 size={16} />
        </button>
      </div>
      {note.text.trim() && <p className="note-text">{note.text.trim()}</p>}
      {note.line.length > 0 && (
        <div className="kept-line">
          <Line fen={fen} moves={note.line} score="Line" orientation={orientation} onPlay={onPlay} />
          <button type="button" className="icon" onClick={() => remove({ line: [] })} title="Remove line" aria-label="Remove line">
            <X size={16} />
          </button>
        </div>
      )}
      {undo}
      <NoteProblem book={book} />
    </section>
  )
}

/** What went wrong, and a way to try again. */
export function NoteProblem({ book }: { book: GameNotes }) {
  if (!book.problem) return null
  return (
    <p className="hint" role="alert">
      <span className="error">
        {book.loaded ? "Your note isn't saved yet." : "Your notes didn't load."}
      </span>{' '}
      {book.problem}{' '}
      <button type="button" className="line-move" onClick={book.loaded ? book.flush : book.load}>
        Try again
      </button>
    </p>
  )
}
