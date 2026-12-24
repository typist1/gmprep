import type { ComponentType } from 'react'
import { InsightsPage } from './insights/InsightsPage'
import { OpeningsPage } from './openings/OpeningsPage'
import { PuzzlePage } from './puzzles/PuzzlePage'
import { RepertoirePage } from './repertoire/RepertoirePage'

/** The menu, in order. `to` is the page it opens. */
export const MENU = [
  { name: 'Games', to: '' },
  { name: 'Puzzles', to: 'puzzles' },
  { name: 'Insights', to: 'insights' },
  { name: 'Openings', to: 'openings' },
] as const

interface Page {
  component: ComponentType
  /** The menu entry it belongs to. */
  menu: (typeof MENU)[number]['name']
}

/** Every page besides the game list and reviews, by the first part of its address:
 * #/insights shows `insights`. A page reads the rest of the address itself. */
export const PAGES: Record<string, Page> = {
  puzzles: { component: PuzzlePage, menu: 'Puzzles' },
  insights: { component: InsightsPage, menu: 'Insights' },
  openings: { component: OpeningsPage, menu: 'Openings' },
  repertoire: { component: RepertoirePage, menu: 'Openings' },
}
