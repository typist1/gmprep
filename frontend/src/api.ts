export type Site = 'chess.com' | 'lichess'
export type Color = 'white' | 'black'
export type TimeClass = 'bullet' | 'blitz' | 'rapid' | 'classical' | 'daily'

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

/** Everything here is from White's side. Depth 0 means the game is over. */
export interface LiveEval {
  depth: number
  cp: number | null
  mate: number | null
  win: number
  lines: EngineLine[]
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
