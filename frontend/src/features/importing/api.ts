import { readLines, request } from '../../api'
import type { Color, Site, TimeClass } from '../../api'

export interface Account {
  id: number
  site: Site
  username: string
  last_synced: string | null
  /** Whether new games come in by themselves, and which kinds. */
  auto_import: boolean
  auto_types: TimeClass[]
}

export interface ImportCounts {
  saved: number
  already_had: number
  skipped: Record<string, number>
}

export interface ImportEvent extends ImportCounts {
  type: 'progress' | 'notice' | 'done' | 'error'
  message?: string
}

/** How an import ended, in words. Either one can be empty. */
export interface ImportResult {
  error: string
  summary: string
}

export interface ImportRequest {
  site: Site
  username: string
  mode: 'dates' | 'count' | 'all'
  since?: string
  until?: string
  count?: number
  time_classes: TimeClass[]
}

export interface PgnPreview {
  pgn: string
  white: string | null
  black: string | null
  date_played: string | null
  result: Color | 'draw' | null
  ply_count: number | null
  error: string | null
  suggested_color: Color | null
  /** The PGN has no clock times, though the game had a clock. */
  no_clocks: boolean
}

export async function getAccounts(): Promise<Account[]> {
  return (await request('/api/accounts')).json()
}

/** Calls onEvent for every progress line. The last one is `done` or `error`. */
export async function importGames(
  body: ImportRequest,
  onEvent: (event: ImportEvent) => void,
): Promise<void> {
  const response = await request('/api/import', body)
  let finished = false
  try {
    await readLines<ImportEvent>(response, (event) => {
      finished = event.type === 'done' || event.type === 'error'
      onEvent(event)
    })
  } catch {
    finished = false
  }
  if (!finished) {
    throw new Error('The import was cut off. Your games so far are saved. Import again to continue.')
  }
}

export async function previewPgn(pgn: string): Promise<PgnPreview[]> {
  return (await (await request('/api/pgn/preview', { pgn })).json()).games
}

export async function importPgn(games: { pgn: string; color: Color }[]): Promise<ImportCounts> {
  return (await request('/api/pgn/import', { games })).json()
}

export interface SyncEvent {
  type: 'progress' | 'done'
  /** New games so far. */
  saved: number
}

export interface SyncDone extends SyncEvent {
  type: 'done'
  /** How many accounts were looked at. 0 when it isn't time yet. */
  checked: number
  /** Whether older new games are still to come. */
  behind: boolean
  problems: string[]
}

/** Asks for new games. The server decides whether it's time to look. */
export async function syncGames(onProgress: (saved: number) => void): Promise<SyncDone> {
  let done: SyncDone | null = null
  await readLines<SyncEvent | SyncDone>(await request('/api/sync', {}), (event) => {
    if ('checked' in event) done = event
    else onProgress(event.saved)
  })
  if (!done) throw new Error('The check for new games was cut off.')
  return done
}

export async function setAutoImport({ id, auto_import, auto_types }: Account): Promise<void> {
  await request(`/api/accounts/${id}/auto`, { on: auto_import, types: auto_types })
}
