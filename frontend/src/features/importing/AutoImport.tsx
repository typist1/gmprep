import { useState } from 'react'
import type { TimeClass } from '../../api'
import { messageOf } from '../../lib/format'
import type { Account } from './api'
import { setAutoImport } from './api'
import './importing.css'

const SITE_NAMES = { 'chess.com': 'Chess.com', lichess: 'Lichess' }

interface Props {
  accounts: Account[]
  typesFor: (site: Account['site']) => TimeClass[]
  onChange: (account: Account) => void
}

/** Which accounts bring in new games by themselves, and which kinds. */
export function AutoImport({ accounts, typesFor, onChange }: Props) {
  const [error, setError] = useState('')
  if (accounts.length === 0) return null

  async function change(old: Account, changes: Partial<Account>) {
    const account = { ...old, ...changes }
    setError('')
    onChange(account)
    try {
      await setAutoImport(account)
    } catch (problem) {
      onChange(old)
      setError(messageOf(problem))
    }
  }

  return (
    <section className="auto-import" aria-labelledby="auto-title">
      <h2 id="auto-title">Automatic imports</h2>
      <p className="hint">New games from these accounts come in while gmPrep is open.</p>
      <ul>
        {accounts.map((account) => {
          const { id, site, username, auto_import, auto_types } = account
          return (
            <li key={id}>
              <label className="auto-account">
                <input
                  type="checkbox"
                  checked={auto_import}
                  onChange={() => change(account, { auto_import: !auto_import })}
                />
                <span>{username}</span>
                <span className="muted">{SITE_NAMES[site]}</span>
              </label>
              {auto_import && (
                <div className="checks" role="group" aria-label={`Game types for ${username}`}>
                  {typesFor(site).map((name) => {
                    const chosen = auto_types.includes(name)
                    return (
                      <label key={name}>
                        <input
                          type="checkbox"
                          checked={chosen}
                          disabled={chosen && auto_types.length === 1} // one has to stay
                          onChange={() =>
                            change(account, {
                              auto_types: chosen
                                ? auto_types.filter((type) => type !== name)
                                : [...auto_types, name],
                            })
                          }
                        />
                        {name}
                      </label>
                    )
                  })}
                </div>
              )}
            </li>
          )
        })}
      </ul>
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  )
}
