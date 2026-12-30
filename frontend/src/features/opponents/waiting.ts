import type { Site } from '../../api'
import type { Everyone, Fetching, Opponent } from './api'

/** What a player is called here, since they have no id before their games are in. */
export const keyOf = ({ site, username }: { site: Site; username: string }) => `${site}/${username}`

export type Waiting =
  | { step: 'fetching'; key: string; name: string; fetching: Fetching }
  | { step: 'checking'; key: string; name: string; opponent: Opponent }
  | { step: 'ready'; key: string; name: string; opponent: Opponent }
  | { step: 'failed'; key: string; name: string; message: string; id: number | null }

export const isChecking = ({ checked, games }: Opponent) => checked < games

/** Everyone the app is busy with right now. */
export function busyWith({ opponents, fetching }: Everyone): string[] {
  const keys = [...fetching.filter(({ error }) => !error), ...opponents.filter(isChecking)].map(keyOf)
  return [...new Set(keys)]
}

/** How it is going with a player I'm waiting for. */
export function statusOf(key: string, { opponents, fetching }: Everyone): Waiting {
  const opponent = opponents.find((one) => keyOf(one) === key)
  const coming = fetching.find((one) => keyOf(one) === key)
  const name = opponent?.name ?? key.slice(key.indexOf('/') + 1)
  if (coming?.error) return { step: 'failed', key, name, message: coming.error, id: coming.id }
  if (coming) return { step: 'fetching', key, name, fetching: coming }
  if (!opponent) {
    return { step: 'failed', key, name, message: 'Getting their games was cut off. Try again.', id: null }
  }
  return { step: isChecking(opponent) ? 'checking' : 'ready', key, name, opponent }
}
