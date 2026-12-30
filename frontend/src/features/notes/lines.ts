import type { Color } from '../../api'
import { gamePly, movesTo } from '../../lib/tree'
import type { Tree } from '../../lib/tree'

/** The move a tried line belongs to, always one of the user's if there is one: the move it
 * replaces, or the one it answers. The line starts from the position before that move. */
export function lineAt(tree: Tree, at: number, color: Color): { ply: number; line: string[] } {
  const left = gamePly(tree, at)
  const last = tree.filter((node) => node.inGame).length - 1
  const mine = (ply: number) => (ply % 2 === 1) === (color === 'white')
  const fits = [left + 1, left].filter((ply) => ply >= 1 && ply <= last)
  const ply = fits.find(mine) ?? fits[0]
  return { ply, line: movesTo(tree, at).slice(ply - 1) }
}
