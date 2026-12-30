import type { Verdict } from './api'

export interface Draft {
  candidates: string
  line: string
  verdict: Verdict | null
}

const KEY = 'calculate'

/** What was typed for this position, so a reload doesn't throw away ten minutes of work.
 * Only the latest position is kept. */
export function loadDraft(id: number): Draft {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) ?? 'null')
    if (saved?.id === id) return saved.draft
  } catch {
    // Storage can be blocked. Then there is just no draft.
  }
  return { candidates: '', line: '', verdict: null }
}

export function saveDraft(id: number, draft: Draft | null): void {
  try {
    if (draft) localStorage.setItem(KEY, JSON.stringify({ id, draft }))
    else localStorage.removeItem(KEY)
  } catch {
    // The same
  }
}
