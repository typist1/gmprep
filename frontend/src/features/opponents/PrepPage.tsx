import { useEffect, useState } from 'react'
import type { BoardArrow } from '../../components/Board'
import { LiveLines } from '../../components/LiveLines'
import { messageOf } from '../../lib/format'
import { MAX_PLY, addressOf, positionOf } from '../../lib/walk'
import { openingsPath } from '../openings/api'
import { Path } from '../openings/parts'
import { useWalk, useWalkEval } from '../openings/useWalk'
import { WalkLayout } from '../openings/WalkLayout'
import { MyMove } from '../repertoire/MyMove'
import { useSaved } from '../repertoire/useSaved'
import { getPrep } from './api'
import type { Prep } from './api'
import {
  Changes, Exploits, Likely, Meetings, MovesHere, NewestGames, OnTime, PrepareList, Punish, TheirOpenings, TheirTactics,
} from './parts'
import { Progress } from './Progress'
import { useWaiting } from './useWaiting'
import { keyOf, statusOf } from './waiting'
import { count, opener, tally } from './words'
import '../openings/openings.css'
import './opponents.css'

/** Loads again when `version` changes: after a saved move, which changes what is left to
 * prepare, and when more of their games are checked. The old one stays until then. */
function usePrep(path: string, version: string) {
  const [loaded, setLoaded] = useState<{ path: string; data: Prep } | null>(null)
  const [error, setError] = useState('')
  const [tries, setTries] = useState(0)

  useEffect(() => {
    let current = true
    getPrep(path).then(
      (data) => {
        if (!current) return
        setLoaded({ path, data })
        setError('')
      },
      (problem) => current && setError(messageOf(problem)),
    )
    return () => {
      current = false
    }
  }, [path, version, tries])

  return {
    data: loaded?.path === path ? loaded.data : null,
    opponent: loaded?.data.opponent,
    error,
    retry: () => setTries((tried) => tried + 1),
  }
}

/** Every tenth of the way, so the page doesn't load again every two seconds. */
const checkedStep = (checked: number, games: number) => Math.floor((10 * checked) / Math.max(1, games))

/** What one opponent plays, and where it meets my own openings. */
export function PrepPage({ id }: { id: number }) {
  const walk = useWalk(`opponents/${id}`)
  const { color, type, since, days, cut, side, line, at, steps, moves, fen, myTurn, here, go, play } = walk
  const saved = useSaved(walk.visit)
  const filter = openingsPath({ color, timeClass: type, since })
  const { everyone, stuck } = useWaiting()
  const current = everyone?.opponents.find((one) => one.id === id)
  const status = current && everyone ? statusOf(keyOf(current), everyone) : null
  const running = status?.step === 'fetching' || status?.step === 'checking' ? status : null
  const news = current ? `${current.fetched_at} ${checkedStep(current.checked, current.games)}` : ''
  const { data, opponent, error, retry } = usePrep(
    filter.replace('/api/openings', `/api/opponents/${id}`),
    `${saved.version} ${news}`,
  )
  const look = useWalkEval(walk, data)
  const { position, showLines, live } = look
  const name = opponent?.name ?? 'Your opponent'

  const key = positionOf(fen)
  const savedMove = myTurn ? saved.moves?.[key] : undefined
  const most = position?.moves.toSorted((a, b) => b.games - a.games)[0]
  const open = (next: string[]) => go(next, next.length)

  const arrows: BoardArrow[] = []
  const mistake = data?.after_mistake[key]
  const best = showLines ? (live.result?.lines[0]?.move ?? mistake?.punish[0]) : mistake?.punish[0]
  if (best && best !== savedMove) arrows.push({ uci: best, color: 'best' })
  if (savedMove) arrows.push({ uci: savedMove, color: 'primary' })

  const todo = data ? [...data.exploits, ...data.prepare] : []
  const nextUp = todo[(todo.findIndex((row) => row.line.join('-') === here) + 1) % todo.length]

  function details() {
    if (error && !data) {
      return (
        <div className="empty">
          <p className="error" role="alert">{error}</p>
          <button type="button" onClick={retry}>Try again</button>
        </div>
      )
    }
    if (!data) {
      return <div className="loading openings-loading" aria-busy="true" aria-label="Loading their games" />
    }
    const theirSide = color === 'white' ? 'Black' : 'White'
    if (data.total === 0) {
      return (
        <div className="empty">
          <p>{name} has no games as {theirSide} that match this.</p>
          {(type || days) && (
            <button type="button" onClick={() => walk.change({ type: null, days: null })}>
              Clear filters
            </button>
          )}
        </div>
      )
    }
    const notices = (
      <>
        {cut && (
          <p className="muted" role="status">
            The address had a move that can't be played, so the line stops here.
          </p>
        )}
        {error && <p className="error" role="alert">{error}</p>}
      </>
    )
    const stockfish = showLines && (
      <section>
        <LiveLines live={live} fen={fen} orientation={side} onPlay={play} />
      </section>
    )
    const table = position && (
      <MovesHere data={data} position={position} walk={walk} saved={saved.moves ?? {}} />
    )
    if (at === 0) {
      const first = opener(data, color, saved.moves ?? {})
      return (
        <>
          <h1>{name} as {theirSide}</h1>
          <p>
            {first ??
              `${count(data.total, 'game')}. ${
                color === 'white'
                  ? 'Play your first move to see what they answer.'
                  : 'Too few to say what they open with.'
              }`}
          </p>
          {notices}
          {stockfish}
          {running && <Progress waiting={running} stuck={stuck} />}
          <Exploits data={data} busy={!!running} onOpen={open} />
          <Likely likely={data.likely} onOpen={open} />
          <PrepareList data={data} onOpen={open} />
          <TheirTactics tactics={data.tactics} onOpen={open} />
          <Changes changes={data.changes} onOpen={open} />
          <Meetings met={data.met} />
          {table}
          <TheirOpenings openings={data.openings} onOpen={open} />
          <OnTime rows={data.on_time} />
        </>
      )
    }
    const punish = mistake && <Punish mistake={mistake} walk={walk} />
    const path = <Path steps={steps} at={at} onGo={(to) => go(line, to)} />
    if (!position) {
      return (
        <>
          <h1>{mistake ? 'From one of their games' : 'New for them'}</h1>
          {path}
          {punish}
          <p className="muted">
            {at >= MAX_PLY
              ? 'This page stops after move 15.'
              : 'At most one of their games that match this got here.'}
          </p>
          <MyMove walk={walk} saved={saved} />
          {stockfish}
        </>
      )
    }
    return (
      <>
        <h1>{position.name ?? 'Unnamed opening'}</h1>
        {path}
        <p>Their {tally(position)}.</p>
        <p className="muted">
          {position.mine.games ? (
            <>
              <a href={addressOf({ color, type: null, days: null, moves })}>
                Your {tally(position.mine)}
              </a>
              .
            </>
          ) : (
            'None of your games got here.'
          )}
        </p>
        {notices}
        {punish}
        {stockfish}
        <MyMove walk={walk} saved={saved} />
        {table}
        <NewestGames data={data} position={position} ply={at} />
      </>
    )
  }

  const usual = myTurn ? data?.usual[key] : undefined
  return (
    <WalkLayout
      walk={walk}
      look={look}
      data={data}
      top={
        <nav className="tabs" aria-label="Opponents">
          <a href="#/opponents">All opponents</a>
        </nav>
      }
      them={name}
      label={mistake && mistake.line.at(-1) === walk.step?.uci ? mistake.label : null}
      arrows={arrows}
      next={savedMove ?? usual ?? most?.uci}
      action={
        <button
          type="button"
          className="go"
          title="The next position where they go wrong, or that you should get ready for"
          disabled={!nextUp}
          onClick={() => nextUp && open(nextUp.line)}
        >
          {nextUp ? 'Next to prepare' : 'Nothing to prepare'}
        </button>
      }
    >
      {details()}
    </WalkLayout>
  )
}
