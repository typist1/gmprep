import { useEffect, useState } from 'react'
import { messageOf, toDateInput } from '../../lib/format'
import { getOpenings } from './api'
import type { Openings } from './api'

interface Loaded {
  path: string
  data: Openings
}

/** Kept after leaving, so coming Back from a game shows the page at once. */
let remembered: Loaded | null = null

/** Loads the openings behind a filter. Null while another filter's are still loaded. */
export function useOpenings(path: string) {
  const [loaded, setLoaded] = useState(remembered)
  const [problem, setProblem] = useState({ path: '', message: '' })
  const [tries, setTries] = useState(0)

  useEffect(() => {
    let current = true
    getOpenings(path, toDateInput(new Date())).then(
      (data) => {
        if (!current) return
        remembered = { path, data }
        setLoaded(remembered)
        setProblem({ path: '', message: '' })
      },
      (error) => current && setProblem({ path, message: messageOf(error) }),
    )
    return () => {
      current = false
    }
  }, [path, tries])

  return {
    data: loaded?.path === path ? loaded.data : null,
    error: problem.path === path ? problem.message : '',
    retry: () => setTries((count) => count + 1),
  }
}
