import { useEffect, useSyncExternalStore } from 'react'
import { X } from 'lucide-react'
import { dismiss, useWaiting } from './useWaiting'
import { statusOf } from './waiting'
import './opponents.css'

function subscribe(onChange: () => void) {
  window.addEventListener('hashchange', onChange)
  return () => window.removeEventListener('hashchange', onChange)
}

/** 'list', an opponent's id, or null on every other page. */
function openHere(): string | null {
  const match = /^#\/opponents(?:\/(\d+))?/.exec(location.hash)
  return match && (match[1] ?? 'list')
}

/** In the corner of every page, once an opponent is ready or getting their games failed. How
 * far it is only shows on the opponent pages. */
export function OpponentNotes() {
  const { everyone, watched } = useWaiting()
  const here = useSyncExternalStore(subscribe, openHere)
  const all = everyone ? watched.map((key) => statusOf(key, everyone)) : []
  // Their own page already shows it.
  const seen = all.find((one) => one.step === 'ready' && String(one.opponent.id) === here)?.key

  useEffect(() => {
    if (seen) dismiss(seen)
  }, [seen])

  const shown = all.filter((one) => one.key !== seen)
  return (
    <div className="corner-notes" role="status">
      {shown.map((one) =>
        one.step === 'ready' || one.step === 'failed' ? (
          <div key={one.key} className="corner-note">
            {one.step === 'ready' ? (
              <p>
                {one.name} is ready. <a href={`#/opponents/${one.opponent.id}/white`}>Prepare</a>
              </p>
            ) : (
              <p>
                Couldn't get {one.name}'s games. {one.message}{' '}
                {here !== 'list' && <a href="#/opponents">Opponents</a>}
              </p>
            )}
            <button type="button" className="icon" title="Close" aria-label="Close" onClick={() => dismiss(one.key)}>
              <X size={18} />
            </button>
          </div>
        ) : null,
      )}
    </div>
  )
}
