import { useEffect, useState, useSyncExternalStore } from 'react'
import { getNotes, saveNote } from './api'
import { draftsOf, keepDraft } from './drafts'
import { Notebook } from './notebook'
import type { Shown } from './notebook'

export type GameNotes = Shown & Pick<Notebook, 'load' | 'change' | 'flush'>

/** The user's notes on one game. The game can't change while this is on the page. */
export function useNotes(gameId: number): GameNotes {
  const [book] = useState(
    () =>
      new Notebook({
        load: () => getNotes(gameId),
        save: (ply, note) => saveNote(gameId, ply, note),
        drafts: () => draftsOf(gameId),
        keepDraft: (ply, note) => keepDraft(gameId, ply, note),
      }),
  )
  const shown = useSyncExternalStore(book.subscribe, book.current)
  useEffect(() => {
    book.load()
    return book.flush
  }, [book])
  return { ...shown, load: book.load, change: book.change, flush: book.flush }
}
