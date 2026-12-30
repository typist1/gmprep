import { readLines, request } from '../../api'
import type { Account } from '../../api'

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
