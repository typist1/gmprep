import { useCallback, useEffect, useState } from 'react'
import { messageOf } from '../../lib/format'
import { getSavedMoves, removeMove, saveMoves } from './api'
import type { Change, Choice, SavedMoves } from './api'

/** Kept after leaving, so the next page shows it at once. */
let remembered: SavedMoves | null = null

interface Note {
  text: string
  /** Saving these puts everything back. */
  undo: Choice[]
  visit: number
}

export type Saved = ReturnType<typeof useSaved>

/** The saved moves. Changes show right away and are undone if they can't be saved.
 * The note about the last change goes away with the next step, which changes `visit`. */
export function useSaved(visit: number) {
  const [moves, setMoves] = useState(remembered)
  const [note, setNote] = useState<Note | null>(null)
  const [error, setError] = useState('')
  const [version, setVersion] = useState(0) // counts finished changes

  const patch = useCallback((choices: Choice[]) => {
    const next = { ...remembered }
    for (const { position, move } of choices) {
      if (move) next[position] = move
      else delete next[position]
    }
    remembered = next
    setMoves(next)
  }, [])

  const load = useCallback(
    () =>
      getSavedMoves().then((found) => {
        remembered = found
        setMoves(found)
      }),
    [],
  )

  useEffect(() => {
    load().catch((problem) => setError(messageOf(problem)))
  }, [load])

  /** `shown` is what to show before the server has answered. Resolves to null if it failed. */
  async function change<T extends Change>(
    send: () => Promise<T>,
    describe: (result: T) => string,
    shown: Choice[] = [],
  ): Promise<T | null> {
    setNote(null)
    setError('')
    patch(shown)
    try {
      const result = await send()
      if (!shown.length || result.before.length > shown.length) await load()
      setNote({ text: describe(result), undo: result.before, visit })
      setVersion((count) => count + 1)
      return result
    } catch (problem) {
      setError(messageOf(problem))
      load().catch(() => {}) // the message above already says it
      return null
    }
  }

  return {
    moves,
    note: note?.visit === visit ? note : null,
    error,
    version,
    change,
    save: (choices: Choice[], text: string) => change(() => saveMoves(choices), () => text, choices),
    remove: (position: string) =>
      change(
        () => removeMove(position),
        ({ before }) => {
          const after = before.length - 1
          if (after < 1) return 'Removed.'
          return `Removed, with the ${after === 1 ? 'move' : `${after} moves`} only it led to.`
        },
        [{ position, move: null }],
      ),
    undo: () => note && change(() => saveMoves(note.undo), () => 'Undone.', note.undo),
  }
}
