import { useSyncExternalStore } from 'react'
import type { Site } from '../../api'
import { messageOf } from '../../lib/format'
import { fetchOpponent, forgetFetching, getOpponents, removeOpponent } from './api'
import type { Everyone, Opponent } from './api'
import { busyWith, keyOf, statusOf } from './waiting'

const POLL_MS = 2000
const SLOW_POLL_MS = 10_000
/** The worker saves every few seconds. After this long it probably isn't running. */
const STUCK_MS = 45_000
const STORED = 'opponents-waiting'

interface State {
  everyone: Everyone | null
  error: string
  /** Players to say something about once they are ready. Survives closing the tab. */
  watched: string[]
  /** Nothing has been checked for a while. */
  stuck: boolean
}

function stored(): string[] {
  try {
    const keys: unknown = JSON.parse(localStorage.getItem(STORED) ?? '[]')
    return Array.isArray(keys) ? keys.filter((key) => typeof key === 'string') : []
  } catch {
    return []
  }
}

let state: State = { everyone: null, error: '', watched: stored(), stuck: false }
let timer: number | undefined
let asked = 0
let moved = { done: '', at: 0 }
const listeners = new Set<() => void>()

function change(next: Partial<State>) {
  state = { ...state, ...next }
  if (next.watched) {
    try {
      localStorage.setItem(STORED, JSON.stringify(next.watched))
    } catch {
      // Then the notes only last until the page is closed.
    }
  }
  for (const listener of listeners) listener()
}

/** Asks how it's going, and again for as long as something is. */
async function refresh() {
  window.clearTimeout(timer)
  const ticket = ++asked
  let again = state.watched.length > 0
  try {
    const everyone = await getOpponents()
    if (ticket !== asked) return
    const busy = busyWith(everyone)
    const done = everyone.opponents.map(({ id, checked }) => `${id}:${checked}`).join()
    if (done !== moved.done || everyone.fetching.some(({ error }) => !error)) {
      moved = { done, at: Date.now() }
    }
    change({
      everyone,
      error: '',
      watched: [...new Set([...state.watched, ...busy])],
      stuck: busy.length > 0 && Date.now() - moved.at > STUCK_MS,
    })
    again = busy.length > 0
  } catch (problem) {
    if (ticket !== asked) return
    change({ error: messageOf(problem) })
  }
  if (again) timer = window.setTimeout(refresh, state.stuck || state.error ? SLOW_POLL_MS : POLL_MS)
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  if (listeners.size === 1) refresh()
  return () => {
    listeners.delete(listener)
    if (listeners.size === 0) window.clearTimeout(timer)
  }
}

/** Everyone I saved, and how it's going with the ones on their way. Shared by all pages. */
export const useWaiting = () => useSyncExternalStore(subscribe, () => state)

export async function getGames(site: Site, username: string): Promise<void> {
  await fetchOpponent(site, username)
  change({ watched: [...new Set([...state.watched, keyOf({ site, username })])] })
  await refresh()
}

export async function remove(opponent: Opponent): Promise<void> {
  await removeOpponent(opponent.id)
  change({ watched: state.watched.filter((key) => key !== keyOf(opponent)) })
  await refresh()
}

/** I've seen it, so it doesn't have to be said again. */
export function dismiss(key: string): void {
  if (!state.watched.includes(key) || !state.everyone) return
  const status = statusOf(key, state.everyone)
  change({ watched: state.watched.filter((one) => one !== key) })
  // If this fails, the server forgets it when the player is tried again.
  if (status.step === 'failed' && status.id !== null) forgetFetching(status.id).then(refresh, () => {})
}
