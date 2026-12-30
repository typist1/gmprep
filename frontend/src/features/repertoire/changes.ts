import { sanOf } from '../../lib/choices'
import type { MyPly } from '../../lib/choices'
import type { PgnChange, SavedMoves } from './api'

/** What saving a line would do to the saved moves. */
export function changesTo(plies: MyPly[], saved: SavedMoves) {
  const changes = plies.filter(({ position, move }) => saved[position] !== move)
  return {
    changes,
    /** The ones that replace another move. */
    replaced: changes.flatMap((ply) => {
      const old = saved[ply.position]
      return old ? [{ ...ply, old: sanOf(ply.position, old) }] : []
    }),
  }
}

const many = (count: number, one: string) => `${count} ${one}${count === 1 ? '' : 's'}`

/** What an import did, and what it left alone. */
export function importNote({ before, different, left_out, others, unreadable }: PgnChange): string {
  const parts = [before.length ? `Added ${many(before.length, 'move')}.` : 'Nothing new to add.']
  if (different) parts.push(`You kept your own move in ${many(different, 'position')}.`)
  if (left_out) {
    parts.push(`${many(left_out, 'move')} after a different choice ${left_out === 1 ? 'was' : 'were'} left out.`)
  }
  if (others) parts.push(`${many(others, 'other option')} for your moves ${others === 1 ? 'was' : 'were'} skipped.`)
  if (unreadable) parts.push(`${many(unreadable, 'game')} couldn't be read to the end.`)
  return parts.join(' ')
}
