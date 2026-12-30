import { useSyncExternalStore } from 'react'
import { OpponentList } from './OpponentList'
import { PrepPage } from './PrepPage'

function subscribe(onChange: () => void) {
  window.addEventListener('hashchange', onChange)
  return () => window.removeEventListener('hashchange', onChange)
}

const openId = () => Number(/^#\/opponents\/(\d+)/.exec(location.hash)?.[1] ?? 0)

/** #/opponents has everyone I saved, and #/opponents/3/white/e2e4 prepares for one. */
export function OpponentsPage() {
  const id = useSyncExternalStore(subscribe, openId)
  return id ? <PrepPage key={id} id={id} /> : <OpponentList />
}
