import { useEffect, useState } from 'react'
import type { Color } from '../../api'
import { lastMoves } from '../../lib/choices'
import { messageOf } from '../../lib/format'
import { getAnswer, getUnmet, queryOf } from './api'
import type { Unmet } from './api'
import { OthersSwitch, Problem } from './parts'
import { WAIT_MS } from './useOthers'
import type { Others } from './useOthers'

const FIRST = 5

/** Kept after leaving, so coming back to the start shows the list at once. */
let remembered: { key: string; found: Unmet } | null = null

/** The list, after looking up what it still needs, one position at a time. */
function useUnmet(color: Color, { players, type }: Others, version: number) {
  const key = players ? `${color} ${queryOf(players, type)}` : ''
  const [loaded, setLoaded] = useState(remembered)
  const [work, setWork] = useState({ key: '', left: 0, error: '' })

  useEffect(() => {
    if (!players) return
    let current = true
    async function run() {
      const asked = new Set<string>()
      for (;;) {
        const found = await getUnmet(color, players!, type)
        if (!current) return
        remembered = { key, found }
        setLoaded(remembered)
        const next = found.missing.filter((position) => !asked.has(position))
        setWork({ key, left: next.length, error: '' })
        if (!next.length) return
        for (const [index, position] of next.entries()) {
          await getAnswer(position, players!, type)
          if (!current) return
          asked.add(position)
          setWork({ key, left: next.length - index, error: '' })
        }
      }
    }
    const timer = window.setTimeout(() => {
      run().catch((problem) => current && setWork({ key, left: 0, error: messageOf(problem) }))
    }, WAIT_MS)
    return () => {
      current = false
      window.clearTimeout(timer)
    }
  }, [key, color, players, type, version])

  return {
    found: loaded?.key === key ? loaded.found : null,
    left: work.key === key ? work.left : 0,
    error: work.key === key ? work.error : '',
  }
}

interface Props {
  color: Color
  others: Others
  /** Changes with the saved moves. */
  version: number
  onOpen: (line: string[]) => void
}

/** Common replies the user has no answer for, because their games never had them. */
export function UnmetList({ color, others, version, onOpen }: Props) {
  const { found, left, error } = useUnmet(color, others, version)
  const [all, setAll] = useState(false)
  const button = <OthersSwitch others={others} invite="Look for common replies you haven't met yet" />
  if (!others.players) return <section>{button}</section>
  const replies = found?.replies ?? []
  const busy = !error && (!found || left > 0)
  return (
    <section>
      <h2>Common replies you aren't ready for</h2>
      {button}
      {error && <Problem text={error} />}
      {busy && (
        <p className="muted loading" role="status">
          {left ? `Looking up your lines on Lichess, ${left} to go` : 'Looking at your lines'}
        </p>
      )}
      {!busy && found && (
        <>
          <p className="muted">
            {replies.length
              ? `${found.who}. How often each one comes up if you keep to your lines.`
              : !error && `${found.who}. You have an answer to every common reply.`}
          </p>
          {(all ? replies : replies.slice(0, FIRST)).map(({ line, name, one_in, met }) => (
            <button key={line.join()} type="button" className="opening-row" onClick={() => onOpen(line)}>
              <span>{lastMoves(line)}</span>
              <small>{name ?? 'Unnamed opening'}</small>
              <small>{one_in === 1 ? 'Nearly every game' : `1 in ${one_in} games`}{met > 0 && ', met once'}</small>
            </button>
          ))}
          {!all && replies.length > FIRST && (
            <button type="button" className="show-all" onClick={() => setAll(true)}>
              Show all {replies.length}
            </button>
          )}
        </>
      )}
    </section>
  )
}
