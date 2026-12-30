import { daysAway, shortDate } from '../../lib/format'
import { IN_SESSION } from '../../lib/session'
import type { Step } from './api'

interface StepText<S extends Step> {
  title: (step: S) => string
  note: (step: S) => string
  /** Where it opens. */
  to: (step: S) => string
  /** What comes back later, for the end of the session. Can be empty. */
  later?: (step: S) => string
}

const puzzles = (count: number) => (count === 1 ? '1 puzzle' : `${count} puzzles`)

/** The words and address of every step. The server decides which ones there are today. */
export const STEPS: { [Key in Step['key']]: StepText<Extract<Step, { key: Key }>> } = {
  puzzles: {
    title: ({ total }) => `Solve ${puzzles(total)} from your games`,
    note: ({ done, total }) => (done ? `${done} of ${total} done` : 'Find a better move than you played'),
    to: () => `#/puzzles${IN_SESSION}`,
    later: ({ about: { tomorrow, due_tomorrow, next_due } }) => {
      if (!tomorrow) return next_due ? `The next puzzle comes back ${daysAway(next_due)}.` : ''
      if (!due_tomorrow) return `Tomorrow there ${tomorrow === 1 ? 'is 1 new puzzle' : `are ${tomorrow} new puzzles`}.`
      if (due_tomorrow === tomorrow) {
        return `Tomorrow ${puzzles(tomorrow)} ${tomorrow === 1 ? 'comes' : 'come'} back.`
      }
      return `Tomorrow there are ${puzzles(tomorrow)}, ${due_tomorrow} of them from before.`
    },
  },
  drills: {
    title: ({ total }) => `Drill ${total === 1 ? '1 opening move' : `${total} opening moves`}`,
    note: ({ done, total, about: { fresh } }) => {
      if (done) return `${done} of ${total} done`
      return `From your repertoire${fresh ? `, ${fresh === total ? 'new to you' : `${fresh} of them new`}` : ''}`
    },
    to: () => `#/drills${IN_SESSION}`,
  },
  playout: {
    title: () => 'Win a position you let slip',
    note: () => 'Play it to the end against Stockfish. Can take 5 to 10 minutes',
    to: () => `#/playout${IN_SESSION}`,
  },
  clock: {
    title: ({ total }) => `Decide ${total} positions in seconds`,
    note: ({ done, total }) => (done ? `${done} of ${total} done` : 'You once thought long about each of them'),
    to: () => `#/clock${IN_SESSION}`,
  },
  endgames: {
    title: ({ total }) => (total === 1 ? 'Play 1 endgame' : `Play ${total} endgames`),
    note: ({ done, total }) => (done ? `${done} of ${total} done` : 'Win it or hold it, with every move checked'),
    to: () => `#/endgames${IN_SESSION}`,
  },
  review: {
    title: () => 'Review your newest lost game',
    note: ({ about: { game } }) => {
      if (!game) return ''
      const opponent = (game.color === 'white' ? game.black : game.white) ?? 'an unknown player'
      const date = shortDate(game.date_played).replace('Today', 'today')
      return `Against ${opponent}, ${game.date_played ? date : 'no date'}`
    },
    to: ({ about: { game } }) => `#/games/${game?.id}${IN_SESSION}`,
  },
}

/** The words for a step of any kind. */
export const textOf = (step: Step) => STEPS[step.key] as StepText<Step>

/** Ways to practice for as long as the user likes. */
export const MODES = [
  { name: 'Puzzles', about: 'Every mistake from your games, one after another', to: '#/puzzles' },
  { name: 'Calculate', about: 'Hard positions from your games: write down your whole line, then see where it breaks', to: '#/calculate' },
  { name: 'Play it out', about: "Win the winning positions you didn't, against Stockfish", to: '#/playout' },
  { name: 'Opening drills', about: 'The moves of your repertoire, asked along your lines', to: '#/drills' },
  { name: 'Decide now', about: 'Positions you once thought long about, with only seconds to choose', to: '#/clock' },
  { name: 'Is it safe?', about: 'Moves you played: say which ones your opponent can punish, and how', to: '#/spot' },
  { name: 'Endgames', about: 'The ones to know, and the ones you gave away, with every move checked', to: '#/endgames' },
]
