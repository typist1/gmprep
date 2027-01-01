import { describe, expect, it } from 'vitest'
import { buildTree, describeLine, endOfLine, gamePly, movesTo, pieceOn, playLine } from '../tree'

const GAME = ['e2e4', 'e7e5', 'g1f3']

describe('move tree', () => {
  it('gives game moves their ply as id', () => {
    const tree = buildTree(GAME)
    expect(tree.map((node) => node.san)).toEqual(['', 'e4', 'e5', 'Nf3'])
    expect(tree.every((node, index) => node.id === index && node.ply === index)).toBe(true)
  })

  it('follows a move that already exists', () => {
    const tree = buildTree(GAME)
    expect(playLine(tree, 1, ['e7e5', 'g1f3'])).toEqual([tree, 3])
  })

  it('keeps branches inside branches', () => {
    const [one, sicilian] = playLine(buildTree(GAME), 1, ['c7c5', 'g1f3', 'd7d6'])
    const [two, inner] = playLine(one, sicilian - 1, ['b8c6'])
    expect(movesTo(two, inner)).toEqual(['e2e4', 'c7c5', 'g1f3', 'b8c6'])
    expect(movesTo(two, sicilian)).toEqual(['e2e4', 'c7c5', 'g1f3', 'd7d6'])
    expect(two[1].children[0]).toBe(2) // the game stays the main line
    expect(gamePly(two, inner)).toBe(1)
    expect(endOfLine(two, 0)).toBe(3)
  })

  it('does not change the old tree', () => {
    const tree = buildTree(GAME)
    playLine(tree, 0, ['d2d4'])
    expect(tree[0].children).toEqual([1])
  })

  it('promotes, and stops at illegal moves', () => {
    const start = buildTree([])
    const [tree, end] = playLine(start, 0, 'a2a4 b7b5 a4b5 a7a6 b5a6 c8b7 a6b7 h7h6 b7a8q'.split(' '))
    expect(tree[end].san).toBe('bxa8=Q')
    expect(playLine(tree, end, ['a1a1', 'g8f6'])).toEqual([tree, end])
  })

  it('names pieces', () => {
    expect(pieceOn(buildTree(GAME)[3].fen, 'f3')).toBe('knight on f3')
  })

  it('numbers lines the way the panel shows them', () => {
    const text = (from: number) =>
      describeLine(buildTree(GAME)[from].fen, ['b8c6', 'f1b5', 'a7a6']).map((m) => m.number + m.san)
    expect(text(3)).toEqual(['Nc6', '3. Bb5', 'a6'])
  })
})
