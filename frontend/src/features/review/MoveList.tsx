import { useEffect, useRef } from 'react'
import { StickyNote } from 'lucide-react'
import type { ReviewMove } from '../../api'
import { spentText } from '../../lib/evals'
import { SYMBOLS } from '../../lib/labels'
import type { Tree } from '../../lib/tree'

const LONGEST_BAR = 48

interface Props {
  tree: Tree
  moves: ReviewMove[]
  at: number
  /** Whether the user wrote something about this move. */
  noted: (ply: number) => boolean
  onGo: (id: number) => void
}

export function MoveList({ tree, moves, at, noted, onGo }: Props) {
  const list = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const box = list.current!
    // Scrolls only this list. scrollIntoView could move the page as well.
    function follow() {
      const current = box.querySelector<HTMLElement>('[aria-current]')
      if (!current) {
        box.scrollTop = 0
        return
      }
      const top = current.getBoundingClientRect().top - box.getBoundingClientRect().top
      if (top < 0 || top > box.clientHeight - 32) box.scrollTop += top - box.clientHeight / 2
    }
    follow()
    const resized = new ResizeObserver(follow)
    resized.observe(box)
    return () => resized.disconnect()
  }, [at])

  const longest = Math.max(1, ...moves.map((move) => move.time_spent ?? 0))

  function cell(index: number) {
    const move = moves[index]
    if (!move) return <span />
    const symbol = move.label ? SYMBOLS[move.label] : ''
    return (
      <button
        type="button"
        className="move"
        aria-current={at === move.ply ? 'step' : undefined}
        onClick={() => onGo(move.ply)}
        title={spentText(move.time_spent)}
      >
        <span>
          {move.san}
          {symbol && <b className={`text-${move.label}`}>{symbol}</b>}
          {noted(move.ply) && <StickyNote className="noted" size={12} aria-label="Has a note" />}
        </span>
        {move.time_spent !== null && (
          <i style={{ width: Math.max(2, Math.sqrt(move.time_spent / longest) * LONGEST_BAR) }} />
        )}
      </button>
    )
  }

  /** Branches that leave the game at this position. */
  const branches = (ply: number) =>
    tree[ply].children
      .filter((id) => !tree[id].inGame)
      .map((id) => (
        <div className="branch" key={id}>
          <Branch tree={tree} start={id} at={at} onGo={onGo} />
        </div>
      ))

  const rows = []
  for (let index = 0; index < moves.length; index += 2) {
    rows.push(
      <div key={index}>
        <div className="move-row">
          <span className="number">{index / 2 + 1}</span>
          {cell(index)}
          {cell(index + 1)}
        </div>
        {branches(index)}
        {index + 1 < moves.length && branches(index + 1)}
      </div>,
    )
  }

  return (
    <div className="moves" ref={list} role="group" aria-label="Moves">
      {rows}
      {branches(moves.length)}
    </div>
  )
}

function Branch({ tree, start, at, onGo }: { tree: Tree; start: number; at: number; onGo: (id: number) => void }) {
  const parts: React.ReactNode[] = []
  const push = (id: number, showNumber: boolean) => {
    const { ply, san } = tree[id]
    const white = ply % 2 === 1
    parts.push(
      <button
        key={id}
        type="button"
        className="line-move"
        aria-current={at === id ? 'step' : undefined}
        onClick={() => onGo(id)}
      >
        {(white || showNumber) && `${Math.ceil(ply / 2)}${white ? '.' : '...'} `}
        {san}
      </button>,
    )
  }
  push(start, true)
  let node = tree[start]
  let interrupted = false
  while (node.children.length) {
    const [main, ...others] = node.children
    push(main, interrupted)
    for (const id of others) {
      parts.push(
        <span key={id} className="inner">
          (<Branch tree={tree} start={id} at={at} onGo={onGo} />)
        </span>,
      )
    }
    interrupted = others.length > 0
    node = tree[main]
  }
  return <>{parts}</>
}
