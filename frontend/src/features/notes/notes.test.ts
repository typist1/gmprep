import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { buildTree, playLine } from '../../lib/tree'
import type { Note, Notes } from './api'
import { lineAt } from './lines'
import { Notebook } from './notebook'

beforeEach(() => vi.useFakeTimers())
afterEach(() => vi.useRealTimers())

const words = (text: string): Note => ({ text, line: [] })

/** A notebook whose saves wait until the test finishes them. */
function setup(saved: Notes = {}, drafts: Notes = {}) {
  const sent: { ply: number; text: string; finish: (error?: Error) => Promise<void> }[] = []
  const book = new Notebook({
    load: async () => saved,
    save: (ply, note) =>
      new Promise((done, fail) => {
        const finish = async (error?: Error) => {
          if (error) fail(error)
          else done()
          await vi.advanceTimersByTimeAsync(0)
        }
        sent.push({ ply, text: note.text, finish })
      }),
    drafts: () => ({ ...drafts }),
    keepDraft: (ply, note) => {
      if (note) drafts[ply] = note
      else delete drafts[ply]
    },
  })
  return { book, sent, drafts }
}

test('saves once after a pause, and keeps a draft until then', async () => {
  const { book, sent, drafts } = setup()
  await book.load()
  book.change(3, words('Too'))
  await vi.advanceTimersByTimeAsync(500)
  book.change(3, words('Too fast'))
  await vi.advanceTimersByTimeAsync(500)
  expect(sent).toHaveLength(0)
  expect(drafts[3].text).toBe('Too fast')
  await vi.advanceTimersByTimeAsync(500)
  expect(sent.map(({ text }) => text)).toEqual(['Too fast'])
  await sent[0].finish()
  expect(drafts).toEqual({})
  expect(book.current().unsaved.size).toBe(0)
})

test('sends a newer text only after the older one arrived', async () => {
  const { book, sent, drafts } = setup()
  await book.load()
  book.change(3, words('old'))
  book.flush()
  book.change(3, words('new'))
  book.flush()
  expect(sent).toHaveLength(1)
  await sent[0].finish()
  expect(drafts[3].text).toBe('new')
  expect(sent[1].text).toBe('new')
  await sent[1].finish()
  expect(sent).toHaveLength(2)
  expect(book.current().unsaved.size).toBe(0)
})

test('a failed save keeps the text and can be tried again', async () => {
  const { book, sent, drafts } = setup()
  await book.load()
  book.change(3, words('Too fast'))
  book.flush()
  await sent[0].finish(new Error('No server'))
  expect(book.current().problem).toBe('No server')
  expect(book.current().notes[3].text).toBe('Too fast')
  expect(drafts[3].text).toBe('Too fast')
  book.flush()
  await sent[1].finish()
  expect(book.current().problem).toBe('')
  expect(drafts).toEqual({})
})

test('sends drafts that never arrived, and drops ones that did', async () => {
  const { book, sent, drafts } = setup(
    { 1: words('same'), 2: words('older') },
    { 1: words('same '), 2: words('newer'), 5: words('') },
  )
  await book.load()
  expect(sent.map(({ ply, text }) => [ply, text])).toEqual([[2, 'newer']])
  expect(book.current().notes[2].text).toBe('newer')
  expect(Object.keys(drafts)).toEqual(['2'])
})

test('loading again never replaces what was just typed', async () => {
  const { book } = setup({ 3: words('older') })
  await book.load()
  book.change(3, words('typing'))
  await book.load()
  expect(book.current().notes[3].text).toBe('typing')
})

const GAME = ['e2e4', 'e7e5', 'g1f3', 'b8c6', 'f1c4']

test.each([
  // Leaving the game before one of my moves: it replaces that move.
  ['white', 2, ['f2f4', 'e5f4'], 3, ['f2f4', 'e5f4']],
  ['black', 1, ['c7c5'], 2, ['c7c5']],
  // Leaving it after one of my moves: it follows that move.
  ['white', 3, ['d7d6'], 3, ['g1f3', 'd7d6']],
  ['black', 2, ['f2f4'], 2, ['e7e5', 'f2f4']],
  // At either end, where there's no move of mine to pick.
  ['black', 0, ['d2d4'], 1, ['d2d4']],
  ['black', 5, ['g8f6'], 5, ['f1c4', 'g8f6']],
] as const)('a line as %s after ply %i goes with the right move', (color, from, moves, ply, line) => {
  const [tree, at] = playLine(buildTree(GAME), from, [...moves])
  expect(lineAt(tree, at, color)).toEqual({ ply, line })
})
