import type { Note, Notes } from './api'

const key = (gameId: number) => `notes-${gameId}`

/** Notes the server doesn't have yet, so a closed tab or a stopped server loses nothing. */
export function draftsOf(gameId: number): Notes {
  try {
    return JSON.parse(localStorage.getItem(key(gameId)) ?? '{}')
  } catch {
    return {}
  }
}

/** Without a note, forgets the draft. */
export function keepDraft(gameId: number, ply: number, note?: Note): void {
  const drafts = draftsOf(gameId)
  if (note) drafts[ply] = note
  else delete drafts[ply]
  try {
    if (Object.keys(drafts).length) localStorage.setItem(key(gameId), JSON.stringify(drafts))
    else localStorage.removeItem(key(gameId))
  } catch {
    // The browser doesn't allow it. The note is still saved on the server.
  }
}
