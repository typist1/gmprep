import { request } from '../../api'
import type { Color, Label, Site, Tactic, TimeClass } from '../../api'
import type { Position } from '../openings/api'

export interface Opponent {
  id: number
  site: Site
  username: string
  /** The way they write it. */
  name: string
  fetched_at: string
  games: number
  /** How many of those games the worker is done with. */
  checked: number
}

/** Someone whose games are on their way. */
export interface Fetching {
  id: number
  site: Site
  username: string
  games: number
  /** How far it is, from 0 to 1. */
  part: number
  /** Why it takes longer. */
  message: string | null
  /** Set once it failed. */
  error: string | null
}

export interface Everyone {
  opponents: Opponent[]
  fetching: Fetching[]
}

/** Who has a username, before getting their games. */
export interface Player {
  site: Site
  username: string
  name: string
  real_name: string | null
  title: string | null
  picture: string | null
  ratings: { [type in 'bullet' | 'blitz' | 'rapid']?: number }
  last_seen: string | null
  closed: boolean
}

export interface Found {
  site: Site
  /** The exact name first. Lichess adds others that start with it. */
  players: Player[]
  error: string | null
}

/** Always from the side of whoever's games they are. */
export interface Tally {
  games: number
  won: number
  lost: number
  draw: number
}

export interface PrepMove extends Tally {
  uci: string
  san: string
  /** How many of the user's games had it here. */
  mine: number
  /** Set if it was the user's move and one of those games is analyzed. */
  label: Label | null
}

export interface PrepPosition extends Tally {
  name: string | null
  /** From the user's own analyzed games. */
  eval: Position['eval']
  mine: Tally
  moves: PrepMove[]
  /** Keys of `games`, newest first. */
  newest: number[]
}

/** A position that is likely to come up, where the user isn't ready. */
export interface ToPrepare {
  line: string[]
  name: string | null
  /** How often it should come up, from 0 to 1. */
  chance: number
  /** How many of their games had it. */
  games: number
  /** The user's games that had it, and how many of those had a bad move there. */
  met: number
  bad: number
}

export interface Change {
  line: string[]
  time_class: TimeClass
  /** Out of their `recent` newest games there, and out of the `older` ones. */
  times: number
  recent: number
  before: number
  older: number
}

/** A bad opening move of theirs. */
export interface TheirMistake {
  /** From the start, ending with the bad move. */
  line: string[]
  san: string
  label: Exclude<Label, 'good'>
  /** How often they played it, out of their games that got here. */
  times: number
  games: number
  /** After the move, from White's side. */
  cp: number | null
  mate: number | null
  better: string[]
  /** How to answer it, starting with my move. */
  punish: string[]
  missed: Tactic | null
  allowed: Tactic | null
}

/** One they played more than once. */
export interface Exploit extends TheirMistake {
  /** How often it should come up if I play for it, from 0 to 1. */
  chance: number
  /** My first move on the way that isn't what I usually play. */
  other_plan: { ply: number; san: string } | null
  /** All of my moves on the way are the ones I play anyway. */
  fits: boolean
}

export interface TacticKind {
  name: string
  missed: number
  allowed: number
  examples: { line: string[]; side: 'missed' | 'allowed'; label: Exclude<Label, 'good'> }[]
}

/** How many of the games where every move was checked had a mistake or blunder of theirs. */
interface Checked {
  checked: number
  with_mistake: number
}

export interface TheirOpening extends Tally, Checked {
  name: string
  line: string[]
  /** Only if it's clearly more than chance. */
  stands_out: 'better' | 'worse' | null
}

export interface Prep {
  opponent: Opponent
  total: number
  time_classes: TimeClass[]
  met: {
    id: number
    color: Color
    outcome: 'won' | 'lost' | 'draw'
    time_class: TimeClass | null
    date_played: string | null
    opening_name: string | null
  }[]
  likely: { line: string[]; games: number } | null
  prepare: ToPrepare[]
  changes: Change[]
  exploits: Exploit[]
  /** Every bad move of theirs, by the position after it. */
  after_mistake: { [position: string]: TheirMistake | undefined }
  tactics: Checked & {
    kinds: TacticKind[]
    /** Newest first. */
    mistakes: { line: string[]; label: Exclude<Label, 'good'>; name: string | null }[]
  }
  openings: TheirOpening[]
  on_time: { time_class: TimeClass; lost: number; on_time: number }[]
  /** By their first four FEN fields. */
  positions: { [position: string]: PrepPosition | undefined }
  /** The user's most played good move in a position. */
  usual: { [position: string]: string | undefined }
  games: {
    [id: number]: {
      url: string
      outcome: 'won' | 'lost' | 'draw'
      rival_rating: number | null
      time_class: TimeClass
      played: string
    }
  }
}

export async function getOpponents(): Promise<Everyone> {
  return (await request('/api/opponents')).json()
}

export async function removeOpponent(id: number): Promise<void> {
  await request(`/api/opponents/${id}/remove`, {})
}

export async function getPrep(path: string): Promise<Prep> {
  return (await request(path)).json()
}

/** Looks on both sites. */
export async function findPlayers(username: string): Promise<Found[]> {
  return (await request(`/api/players?${new URLSearchParams({ username })}`)).json()
}

/** Starts getting a player's games, new or again. It goes on without the page. */
export async function fetchOpponent(site: Site, username: string): Promise<void> {
  await request('/api/opponents', { site, username })
}

export async function forgetFetching(id: number): Promise<void> {
  await request(`/api/opponents/fetching/${id}/forget`, {})
}
