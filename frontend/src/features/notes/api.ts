import { request } from '../../api'
import type { Color } from '../../api'

/** The longest text the server takes. */
export const LONGEST = 500
export const LONGEST_LINE = 60

export interface Note {
  text: string
  /** A line the user kept, in UCI, from the position before the note's move. */
  line: string[]
}

/** By ply. 0 is the whole game. */
export type Notes = Record<number, Note>

export async function getNotes(gameId: number): Promise<Notes> {
  const rows: (Note & { ply: number })[] = await (await request(`/api/games/${gameId}/notes`)).json()
  return Object.fromEntries(rows.map(({ ply, text, line }) => [ply, { text, line }]))
}

/** An empty note is deleted. */
export async function saveNote(gameId: number, ply: number, note: Note): Promise<void> {
  await request(`/api/games/${gameId}/notes/${ply}`, note)
}

export interface ListedNote extends Note {
  game_id: number
  ply: number
  updated_at: string
  /** Null for a note on the whole game. */
  san: string | null
  fen_before: string | null
  white: string | null
  black: string | null
  result: Color | 'draw'
  date_played: string | null
  color: Color
}

export async function getAllNotes(): Promise<ListedNote[]> {
  return (await request('/api/notes')).json()
}
