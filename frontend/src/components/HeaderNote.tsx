import type { ReactNode } from 'react'
import { createPortal } from 'react-dom'

/** Small text at the right end of the top bar, like how many puzzles are left. */
export function HeaderNote({ children }: { children: ReactNode }) {
  const place = document.getElementById('header-note')
  return place && createPortal(<small className="puzzles-left">{children}</small>, place)
}
