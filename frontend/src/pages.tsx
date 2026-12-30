import type { ComponentType } from 'react'
import { CalculatePage } from './features/calculate/CalculatePage'
import { ClockPage } from './features/clock/ClockPage'
import { DrillsPage } from './features/drills/DrillsPage'
import { EndgamesPage } from './features/endgames/EndgamesPage'
import { InsightsPage } from './features/insights/InsightsPage'
import { NotesPage } from './features/notes/NotesPage'
import { OpeningsPage } from './features/openings/OpeningsPage'
import { OpponentsPage } from './features/opponents/OpponentsPage'
import { PlayoutPage } from './features/playout/PlayoutPage'
import { ProgressPage } from './features/progress/ProgressPage'
import { PuzzlePage } from './features/puzzles/PuzzlePage'
import { RepertoirePage } from './features/repertoire/RepertoirePage'
import { SpotPage } from './features/spotting/SpotPage'
import { TrainPage } from './features/training/TrainPage'

/** The menu, in order. `to` is the page it opens. */
export const MENU = [
  { name: 'Games', to: '' },
  { name: 'Train', to: 'train' },
  { name: 'Openings', to: 'openings' },
  { name: 'Insights', to: 'insights' },
  { name: 'Opponents', to: 'opponents' },
] as const

interface Page {
  component: ComponentType
  /** The menu entry it belongs to. */
  menu: (typeof MENU)[number]['name']
}

/** Every page besides the game list and reviews, by the first part of its address:
 * #/insights shows `insights`. A page reads the rest of the address itself. */
export const PAGES: Record<string, Page> = {
  notes: { component: NotesPage, menu: 'Games' },
  train: { component: TrainPage, menu: 'Train' },
  puzzles: { component: PuzzlePage, menu: 'Train' },
  playout: { component: PlayoutPage, menu: 'Train' },
  drills: { component: DrillsPage, menu: 'Train' },
  clock: { component: ClockPage, menu: 'Train' },
  calculate: { component: CalculatePage, menu: 'Train' },
  spot: { component: SpotPage, menu: 'Train' },
  endgames: { component: EndgamesPage, menu: 'Train' },
  insights: { component: InsightsPage, menu: 'Insights' },
  progress: { component: ProgressPage, menu: 'Insights' },
  openings: { component: OpeningsPage, menu: 'Openings' },
  repertoire: { component: RepertoirePage, menu: 'Openings' },
  opponents: { component: OpponentsPage, menu: 'Opponents' },
}
