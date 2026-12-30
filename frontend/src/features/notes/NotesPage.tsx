import { useEffect, useState } from 'react'
import { messageOf, outcome, shortDate } from '../../lib/format'
import { describeLine } from '../../lib/tree'
import { moveNumber } from '../../lib/walk'
import { getAllNotes } from './api'
import type { ListedNote } from './api'
import './notes.css'

function Row({ note }: { note: ListedNote }) {
  const { game_id, ply, san, fen_before, text, line } = note
  const kept = line.length > 0 && fen_before ? describeLine(fen_before, line) : []
  const opponent = note[note.color === 'white' ? 'black' : 'white'] ?? 'Unknown'
  return (
    <a className="note-row" href={`#/games/${game_id}${ply ? `/${ply}` : ''}`}>
      {text && <p className="note-text">{text}</p>}
      {kept.length > 0 && (
        <p className="muted">
          Line: {moveNumber(ply)}
          {kept.map(({ number, san }) => number + san).join(' ')}
        </p>
      )}
      <small>
        {san ? `${moveNumber(ply)}${san}` : 'The whole game'}, {outcome(note).toLowerCase()} against{' '}
        {opponent}, {shortDate(note.date_played)}
      </small>
    </a>
  )
}

/** Everything the user wrote, to read their own reasons together. */
export function NotesPage() {
  const [notes, setNotes] = useState<ListedNote[] | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let current = true
    getAllNotes().then(
      (found) => current && setNotes(found),
      (problem) => current && setError(messageOf(problem)),
    )
    return () => {
      current = false
    }
  }, [])

  return (
    <main className="page notes">
      <h1>Your notes</h1>
      {error && <p className="error" role="alert">{error}</p>}
      {notes?.length === 0 && (
        <div className="empty">
          <p>No notes yet. Open a game and add one to any move.</p>
          <a href="#/">Go to your games</a>
        </div>
      )}
      {notes?.map((note) => <Row key={`${note.game_id}-${note.ply}`} note={note} />)}
    </main>
  )
}
