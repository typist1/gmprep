export type Site = 'chess.com' | 'lichess'
export type Color = 'white' | 'black'
export type TimeClass = 'bullet' | 'blitz' | 'rapid' | 'classical' | 'daily'

export interface Account {
  id: number
  site: Site
  username: string
  last_synced: string | null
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
  puzzles: number
  color: Color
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

async function request(path: string, body?: unknown): Promise<Response> {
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

export async function getGames(
  offset: number,
  limit = 50,
): Promise<{ total: number; puzzles: number; games: Game[] }> {
  return (await request(`/api/games?limit=${limit}&offset=${offset}`)).json()
}

export async function getAnalysis(): Promise<AnalysisProgress> {
  return (await request('/api/analysis')).json()
}

/** Calls onEvent for every progress line. The last one is `done` or `error`. */
export async function importGames(
  body: ImportRequest,
  onEvent: (event: ImportEvent) => void,
): Promise<void> {
  const response = await request('/api/import', body)
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  let finished = false
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += value
      const lines = buffer.split('\n')
      buffer = lines.pop()!
      for (const line of lines) {
        const event = JSON.parse(line) as ImportEvent
        finished = event.type === 'done' || event.type === 'error'
        onEvent(event)
      }
    }
  } catch {
    finished = false
  }
  if (!finished) {
    throw new Error('The import was cut off. Games saved so far are kept. Import again to continue.')
  }
}

export async function previewPgn(pgn: string): Promise<PgnPreview[]> {
  return (await (await request('/api/pgn/preview', { pgn })).json()).games
}

export async function importPgn(games: { pgn: string; color: Color }[]): Promise<ImportCounts> {
  return (await request('/api/pgn/import', { games })).json()
}
