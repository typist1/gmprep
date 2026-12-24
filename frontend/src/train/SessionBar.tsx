import type { ReactNode } from 'react'

/** Says how far today's session is, at the top of a side panel, with the way back. */
export function SessionBar({ children }: { children: ReactNode }) {
  return (
    <div className="practicing">
      <small role="status">{children}</small>
      <a href="#/train">Back to today's session</a>
    </div>
  )
}
