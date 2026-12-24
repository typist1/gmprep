import { useEffect, useRef, useState } from 'react'
import { Search, X } from 'lucide-react'

const PAUSE = 250 // ms without typing before it searches

interface Props {
  value: string
  onSearch: (search: string) => void
}

/** Searches by itself after a short pause in typing. */
export function SearchBox({ value, onSearch }: Props) {
  const [text, setText] = useState(value)
  const [seen, setSeen] = useState(value)
  const input = useRef<HTMLInputElement>(null)
  // Changed from outside, like "Clear filters" or Back. Leaves a space still being typed.
  if (value !== seen) {
    setSeen(value)
    if (value !== text.trim()) setText(value)
  }

  useEffect(() => {
    const search = text.trim()
    if (search === value) return
    const timer = setTimeout(() => onSearch(search), PAUSE)
    return () => clearTimeout(timer)
  })

  return (
    <div className="search" role="search">
      <Search size={18} aria-hidden="true" />
      <input
        ref={input}
        type="search"
        aria-label="Search by opponent or opening"
        placeholder="Opponent or opening"
        maxLength={100}
        autoComplete="off"
        spellCheck={false}
        value={text}
        onChange={(event) => setText(event.target.value)}
      />
      {text && (
        <button
          type="button"
          className="icon"
          aria-label="Clear search"
          title="Clear search"
          onClick={() => {
            setText('')
            onSearch('')
            input.current?.focus()
          }}
        >
          <X size={18} aria-hidden="true" />
        </button>
      )}
    </div>
  )
}
