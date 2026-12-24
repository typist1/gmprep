import { useState } from 'react'
import { X } from 'lucide-react'
import { ImportForm } from './ImportForm'
import { PgnImport } from './PgnImport'

interface Props {
  ref: React.Ref<HTMLDialogElement>
  onImported: () => void
  onProgress: (message: string) => void
}

/** Stays mounted while closed, so closing it doesn't lose a running import. */
export function ImportDialog({ ref, onImported, onProgress }: Props) {
  const [tab, setTab] = useState<'username' | 'pgn'>('username')
  return (
    <dialog ref={ref} aria-labelledby="import-title">
      <div className="dialog-top">
        <h1 id="import-title">Import games</h1>
        <form method="dialog">
          <button className="icon" title="Close" aria-label="Close">
            <X size={18} />
          </button>
        </form>
      </div>
      <div className="switch" role="group" aria-label="Import method">
        <button type="button" aria-pressed={tab === 'username'} onClick={() => setTab('username')}>
          By username
        </button>
        <button type="button" aria-pressed={tab === 'pgn'} onClick={() => setTab('pgn')}>
          Paste PGN
        </button>
      </div>
      <div hidden={tab !== 'username'}>
        <ImportForm onImported={onImported} onProgress={onProgress} />
      </div>
      <div hidden={tab !== 'pgn'}>
        <PgnImport onImported={onImported} />
      </div>
    </dialog>
  )
}
