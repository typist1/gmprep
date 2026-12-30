import type { PuzzleFilter } from './features/puzzles/filter'

export type Site = 'chess.com' | 'lichess'
export type Color = 'white' | 'black'
export type TimeClass = 'bullet' | 'blitz' | 'rapid' | 'classical' | 'daily'

export interface Account {
  id: number
  site: Site
  username: string
  last_synced: string | null
  /** Whether new games come in by themselves, and which kinds. */
  auto_import: boolean
  auto_types: TimeClass[]
}

export interface Game {
  id: number
  source: Site | 'pgn'
  url: string | null
  white: string | null
  black: string | null
  white_rating: number | null
  black_rating: number | null
  result: Color | 'draw'
  ended: string | null
  date_played: string | null
  base_time: number | null
  increment: number | null
  time_class: TimeClass | null
  rated: boolean | null
  opening_code: string | null
  opening_name: string | null
  ply_count: number
  status: 'pending' | 'first' | 'second' | 'failed'
  white_accuracy: number | null
  black_accuracy: number | null
  /** The user's own. */
  blunders: number
  mistakes: number
  inaccuracies: number
  color: Color
  reviewed: boolean
}

export type Phase = 'opening' | 'middlegame' | 'endgame'

export type Label = 'good' | 'inaccuracy' | 'mistake' | 'blunder'

/** Whether a quick look would have caught a mistake, or only a deep one. */
export type Clarity = 'obvious' | 'subtle'

/** A named reason why a move wins something. `later` is how many of that side's moves come
 * before it in the saved line. */
export type Tactic = { san: string; later: number; pieces: string[] } & (
  | { kind: 'hanging'; how: 'loose' | 'cheap' | 'short'; by: string }
  | { kind: 'pin'; how: 'new' | 'attack' | 'guard' }
  | { kind: 'mate' | 'back-rank'; moves: number }
  | {
      kind: 'fork' | 'skewer' | 'discovered' | 'defender' | 'deflection' | 'trapped' | 'promotion'
    }
)

/** An engine line. cp and mate are from White's side, and moves are UCI. */
export interface EngineLine {
  move: string
  cp: number | null
  mate: number | null
  win: number
  line: string[]
}

/** cp and mate are from White's side. The win values are from the mover's side. */
export interface ReviewMove {
  ply: number
  color: Color
  san: string
  uci: string
  clock_seconds: number | null
  time_spent: number | null
  cp_before: number | null
  mate_before: number | null
  cp_after: number | null
  mate_after: number | null
  best_move: string | null
  win_before: number | null
  win_after: number | null
  win_lost: number | null
  label: Label | null
  phase: Phase | null
  /** Only for the user's own mistakes, once pass 2 has checked them. */
  top_moves: EngineLine[] | null
  punishing_line: string[] | null
  /** Null when it's neither. Can hint at the answer, so show it only with the answer. */
  clarity: Clarity | null
  /** What the move missed, and what it let the opponent do. Gives the answer away too. */
  tactics: { missed: Tactic | null; allowed: Tactic | null }
}

export interface ReviewGame extends Omit<Game, 'blunders' | 'mistakes' | 'ply_count'> {
  error: string | null
  moves: ReviewMove[]
}

/** Everything here is from White's side. Depth 0 means the game is over. */
export interface LiveEval {
  depth: number
  cp: number | null
  mate: number | null
  win: number
  lines: EngineLine[]
}

export interface AnalysisProgress {
  /** Waiting for step 1, where every move gets an eval. */
  pending: number
  /** Done with step 1. */
  analyzed: number
  /** Done with step 2 too, where the user's mistakes get a deeper look. */
  checked: number
  failed: number
  moves_total: number
  moves_done: number
  /** Whether the worker has been busy in the last two minutes. */
  working: boolean
}

export interface ImportCounts {
  saved: number
  already_had: number
  skipped: Record<string, number>
}

export interface ImportEvent extends ImportCounts {
  type: 'progress' | 'notice' | 'done' | 'error'
  message?: string
}

/** How an import ended, in words. Either one can be empty. */
export interface ImportResult {
  error: string
  summary: string
}

export interface ImportRequest {
  site: Site
  username: string
  mode: 'dates' | 'count'
  since?: string
  until?: string
  count?: number
  time_classes: TimeClass[]
}

export interface PgnPreview {
  pgn: string
  white: string | null
  black: string | null
  date_played: string | null
  result: Color | 'draw' | null
  ply_count: number | null
  error: string | null
  suggested_color: Color | null
}

const UNREACHABLE = 'Could not reach the gmPrep server. Is the backend running?'

async function errorMessage(response: Response): Promise<string> {
  try {
    const { detail } = await response.json()
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail) && detail[0]?.msg) {
      return String(detail[0].msg).replace(/^Value error, /, '')
    }
  } catch {
    // The dev proxy answers with an empty body when the backend is down.
  }
  return UNREACHABLE
}

export async function request(path: string, body?: unknown, signal?: AbortSignal): Promise<Response> {
  let response: Response
  try {
    response = await fetch(
      path,
      body === undefined
        ? undefined
        : {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body),
            signal,
          },
    )
  } catch {
    throw new Error(UNREACHABLE)
  }
  if (!response.ok) throw new Error(await errorMessage(response))
  return response
}

export async function getAccounts(): Promise<Account[]> {
  return (await request('/api/accounts')).json()
}

export interface GameFilters {
  /** Words from the opponent's name or the opening. */
  search: string
  timeClass: TimeClass | null
  result: 'won' | 'lost' | 'lost-on-time' | 'draw' | null
  /** Only games that aren't reviewed yet. */
  unreviewed: boolean
}

export interface GamePage {
  /** Games that match the filters. */
  total: number
  /** Everything the user has, whatever the filters are. */
  all_games: number
  time_classes: TimeClass[]
  games: Game[]
}

export async function getGames(
  filters: GameFilters,
  offset: number,
  limit = 50,
): Promise<GamePage> {
  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) })
  if (filters.timeClass) query.set('time_class', filters.timeClass)
  if (filters.result) query.set('result', filters.result)
  if (filters.unreviewed) query.set('unreviewed', 'true')
  if (filters.search) query.set('search', filters.search)
  return (await request(`/api/games?${query}`)).json()
}

export async function getAnalysis(): Promise<AnalysisProgress> {
  return (await request('/api/analysis')).json()
}

/** Calls onItem for every line of a streamed response, as it arrives. */
export async function readLines<T>(response: Response, onItem: (item: T) => void): Promise<void> {
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) return
    buffer += value
    const lines = buffer.split('\n')
    buffer = lines.pop()!
    for (const line of lines) onItem(JSON.parse(line) as T)
  }
}

/** Calls onEvent for every progress line. The last one is `done` or `error`. */
export async function importGames(
  body: ImportRequest,
  onEvent: (event: ImportEvent) => void,
): Promise<void> {
  const response = await request('/api/import', body)
  let finished = false
  try {
    await readLines<ImportEvent>(response, (event) => {
      finished = event.type === 'done' || event.type === 'error'
      onEvent(event)
    })
  } catch {
    finished = false
  }
  if (!finished) {
    throw new Error('The import was cut off. Your games so far are saved. Import again to continue.')
  }
}

export async function getGame(id: number): Promise<ReviewGame> {
  return (await request(`/api/games/${id}`)).json()
}

export async function prioritizeGame(id: number): Promise<void> {
  await request(`/api/games/${id}/prioritize`, {})
}

export async function markReviewed(id: number, reviewed: boolean): Promise<void> {
  await request(`/api/games/${id}/reviewed`, { reviewed })
}

/** How a move tried instead of a mistake compares. cp, mate and win are from White's side. */
export interface Judgement {
  correct: boolean
  is_best: boolean
  is_original: boolean
  label: Label | null
  cp: number | null
  mate: number | null
  win: number
  /** What the opponent answers, and how it goes on. */
  reply: string[]
}

export async function tryMove(gameId: number, ply: number, move: string): Promise<Judgement> {
  return (await request(`/api/games/${gameId}/mistakes/${ply}/try`, { move })).json()
}

/** A position to solve. Holds nothing that gives the answer away. */
export interface Puzzle {
  id: number
  white: string | null
  black: string | null
  white_rating: number | null
  black_rating: number | null
  time_class: TimeClass | null
  date_played: string | null
  color: Color
  fen_before: string
  /** The opponent's move just before. */
  last_move: string | null
  time_left: number | null
  time_spent: number | null
}

export interface NextPuzzle {
  /** Null when nothing is due or new. */
  puzzle: Puzzle | null
  /** All of the user's puzzles, done or not. */
  total: number
  due: number
  fresh: number
  /** When the next one comes back, as YYYY-MM-DD. */
  next_due: string | null
}

export interface PuzzleAnswer {
  game_id: number
  /** The game up to the puzzle. */
  moves_before: string[]
  move: ReviewMove
}

/** A right move with more to find after it only gets the opponent's reply. */
export type PuzzleResult =
  | { reply: string }
  | {
      reply: null
      judgement: Judgement
      next_due: string
      /** Only sent once the puzzle is solved. */
      answer: PuzzleAnswer | null
    }

/** `today` is the user's own date, so puzzles come back in their morning. */
export async function getNextPuzzle(today: string, filter: PuzzleFilter): Promise<NextPuzzle> {
  const query = new URLSearchParams({ today, ...filter })
  return (await request(`/api/puzzles/next?${query}`)).json()
}

export async function getPuzzle(id: number): Promise<Puzzle> {
  return (await request(`/api/puzzles/${id}`)).json()
}

/** `line` is what was played from the puzzle so far, both sides. */
export async function tryPuzzle(
  id: number,
  line: string[],
  move: string,
  seconds: number,
  today: string,
): Promise<PuzzleResult> {
  return (await request(`/api/puzzles/${id}/try`, { line, move, seconds, today })).json()
}

/** The square of the piece to move. Counts as a miss. */
export async function hintPuzzle(
  id: number,
  line: string[],
  today: string,
): Promise<{ next_due: string; square: string }> {
  return (await request(`/api/puzzles/${id}/hint`, { line, today })).json()
}

/** `next_move` is the best move after `line`, or null at the puzzle's first move. */
export async function revealPuzzle(
  id: number,
  line: string[],
  today: string,
): Promise<{ next_due: string; answer: PuzzleAnswer; next_move: EngineLine | null }> {
  return (await request(`/api/puzzles/${id}/reveal`, { line, today })).json()
}

/** Runs live Stockfish until it is deep enough or the signal aborts. */
export async function evaluate(
  moves: string[],
  signal: AbortSignal,
  onResult: (result: LiveEval) => void,
): Promise<void> {
  const response = await request('/api/evaluate', { moves }, signal)
  await readLines<LiveEval | { error: string }>(response, (item) => {
    if ('error' in item) throw new Error(item.error)
    onResult(item)
  })
}

export async function previewPgn(pgn: string): Promise<PgnPreview[]> {
  return (await (await request('/api/pgn/preview', { pgn })).json()).games
}

export async function importPgn(games: { pgn: string; color: Color }[]): Promise<ImportCounts> {
  return (await request('/api/pgn/import', { games })).json()
}
