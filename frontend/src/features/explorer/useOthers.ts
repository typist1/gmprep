import { useEffect, useState } from 'react'
import type { TimeClass } from '../../api'
import { messageOf } from '../../lib/format'
import { positionOf } from '../../lib/walk'
import { getAnswer, queryOf } from './api'
import type { Answer, Players } from './api'

/** Lichess is only asked about positions the user stays on. */
export const WAIT_MS = 500
const CHOICE = 'gmprep.others'

/** Answers this page already got, so stepping back shows them at once. */
const known = new Map<string, Answer>()

/** The last choice. Off until the user asks, because it sends positions to Lichess. */
function lastChoice(): Players | null {
  const choice = localStorage.getItem(CHOICE)
  return choice === 'masters' || choice === 'similar' ? choice : null
}

export type Others = ReturnType<typeof useOthers>

/** What other players play in the position on the board, if the user wants to see it. */
export function useOthers(fen: string, type: TimeClass | null) {
  const [players, setPlayers] = useState(lastChoice)
  const [found, setFound] = useState({ key: '', error: '' }) // the last one that came in
  const position = positionOf(fen)
  const key = players ? `${queryOf(players, type)} ${position}` : ''

  useEffect(() => {
    if (!players || known.has(key)) return
    let current = true
    const timer = window.setTimeout(() => {
      getAnswer(position, players, type).then(
        (answer) => {
          known.set(key, answer)
          if (current) setFound({ key, error: '' })
        },
        (problem) => current && setFound({ key, error: messageOf(problem) }),
      )
    }, WAIT_MS)
    return () => {
      current = false
      window.clearTimeout(timer)
    }
  }, [key, players, position, type])

  return {
    players,
    type,
    answer: known.get(key) ?? null,
    error: found.key === key ? found.error : '',
    choose(next: Players | null) {
      if (next) localStorage.setItem(CHOICE, next)
      else localStorage.removeItem(CHOICE)
      setFound({ key: '', error: '' })
      setPlayers(next)
    },
  }
}
