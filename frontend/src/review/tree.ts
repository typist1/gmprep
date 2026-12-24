import { Chess } from 'chess.js'
import type { Square } from 'chess.js'

/** Every position on the page. A node's id is its index, and game moves use their ply
 * as id, so node 0 is the start and node 5 is the position after ply 5. */
export interface TreeNode {
  id: number
  parent: number | null
  /** The first child continues the line. The others are branches. */
  children: number[]
  ply: number
  san: string
  uci: string
  fen: string
  inGame: boolean
}

export type Tree = TreeNode[]

export function splitUci(uci: string) {
  return { from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] }
}

function add(tree: Tree, parent: number, uci: string, inGame: boolean): [Tree, number] | null {
  const from = tree[parent]
  const existing = from.children.find((id) => tree[id].uci === uci)
  if (existing !== undefined) return [tree, existing]
  const chess = new Chess(from.fen)
  let san: string
  try {
    san = chess.move(splitUci(uci)).san
  } catch {
    return null
  }
  const id = tree.length
  const node = { id, parent, children: [], ply: from.ply + 1, san, uci, fen: chess.fen(), inGame }
  const next = [...tree, node]
  next[parent] = { ...from, children: [...from.children, id] }
  return [next, id]
}

export function buildTree(gameMoves: string[]): Tree {
  let tree: Tree = [
    { id: 0, parent: null, children: [], ply: 0, san: '', uci: '', fen: new Chess().fen(), inGame: true },
  ]
  gameMoves.forEach((uci, index) => {
    const added = add(tree, index, uci, true)
    if (!added) throw new Error('This game has a move that can’t be played.')
    tree = added[0]
  })
  return tree
}

/** Plays moves from a node. A move that is already there is followed, not copied.
 * Stops at the first illegal move. */
export function playLine(tree: Tree, from: number, moves: string[]): [Tree, number] {
  let at = from
  for (const uci of moves) {
    const added = add(tree, at, uci, false)
    if (!added) break
    ;[tree, at] = added
  }
  return [tree, at]
}

/** All moves from the start to this node. */
export function movesTo(tree: Tree, id: number): string[] {
  const moves: string[] = []
  for (let node = tree[id]; node.parent !== null; node = tree[node.parent]) moves.unshift(node.uci)
  return moves
}

/** The last game position on the way to this node. */
export function gamePly(tree: Tree, id: number): number {
  let node = tree[id]
  while (!node.inGame) node = tree[node.parent!]
  return node.ply
}

export function endOfLine(tree: Tree, id: number): number {
  let node = tree[id]
  while (node.children.length) node = tree[node.children[0]]
  return node.id
}

const PIECES = { p: 'pawn', n: 'knight', b: 'bishop', r: 'rook', q: 'queen', k: 'king' }

/** "knight on f3" */
export function pieceOn(fen: string, square: string): string {
  const piece = new Chess(fen).get(square as Square)
  return `${piece ? PIECES[piece.type] : 'piece'} on ${square}`
}

export interface LineMove {
  san: string
  /** Shown before each of White's moves but the first. */
  number: string
  uci: string
  /** The position after the move. */
  fen: string
}

/** An engine line, move by move. Stops at the first illegal move. */
export function describeLine(fen: string, moves: string[]): LineMove[] {
  const chess = new Chess(fen)
  const described: LineMove[] = []
  for (const [index, uci] of moves.entries()) {
    const number = index > 0 && chess.turn() === 'w' ? `${chess.moveNumber()}. ` : ''
    try {
      const { san } = chess.move(splitUci(uci))
      described.push({ san, number, uci, fen: chess.fen() })
    } catch {
      break
    }
  }
  return described
}
