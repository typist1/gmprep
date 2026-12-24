import type { SyncDone } from './api'

export interface SyncNote {
  found: string
  problem: string
}

export const NO_NOTE: SyncNote = { found: '', problem: '' }

const games = (count: number) => `${count} new ${count === 1 ? 'game' : 'games'}`

/** For the slim bar. Empty until there is a new game, since most checks find none. */
export function progressText(saved: number): string {
  return saved > 0 ? `Getting your new games: ${saved} so far` : ''
}

/** What to show after a check. A check that finds nothing leaves the last news alone. */
export function noteAfter(old: SyncNote, { saved, checked, behind, problems }: SyncDone): SyncNote {
  if (checked === 0) return old
  let found = old.found
  if (saved > 0) {
    found = `${games(saved)} came in.`
    if (behind) found += ' There are more. They follow once these are analyzed.'
  }
  return { found, problem: problems.join(' ') }
}
