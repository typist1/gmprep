import { useEffect, useState } from 'react'
import { MovesHere } from '../explorer/parts'
import { UnmetList } from '../explorer/UnmetList'
import { useOthers } from '../explorer/useOthers'
import { messageOf } from '../../lib/format'
import { openingsPath } from '../openings/api'
import { Path } from '../openings/parts'
import { useOpenings } from '../openings/useOpenings'
import { filterOf } from '../drills/rounds'
import { useWalk, useWalkEval } from '../openings/useWalk'
import { START, positionOf } from '../../lib/walk'
import { WalkLayout } from '../openings/WalkLayout'
import type { BoardArrow } from '../../components/Board'
import { LiveLines } from '../../components/LiveLines'
import { getOverview } from './api'
import type { Overview } from './api'
import { MyMove, SavedNote } from './MyMove'
import {
  Aside, GamesLeft, GapList, PgnTools, Replies, SlipList, Standing, Suggestions, YourOpenings,
} from './parts'
import { useSaved } from './useSaved'
import '../openings/openings.css'

/** Kept after leaving, so coming Back from a game shows the page at once. */
let remembered: { path: string; data: Overview } | null = null

/** Loads again after every change to the saved moves. The old one stays until then. */
function useOverview(path: string, version: number) {
  const [loaded, setLoaded] = useState(remembered)
  const [error, setError] = useState('')
  const [tries, setTries] = useState(0)

  useEffect(() => {
    let current = true
    getOverview(path).then(
      (data) => {
        if (!current) return
        remembered = { path, data }
        setLoaded(remembered)
        setError('')
      },
      (problem) => current && setError(messageOf(problem)),
    )
    return () => {
      current = false
    }
  }, [path, version, tries])

  return {
    overview: loaded?.path === path ? loaded.data : null,
    error,
    retry: () => setTries((count) => count + 1),
  }
}

/** The moves the user means to play, and where their games left them. */
export function RepertoirePage() {
  const walk = useWalk('repertoire')
  const { color, type, since, cut, side, line, at, steps, step, fen, myTurn, here, go, play } = walk
  const filter = openingsPath({ color, timeClass: type, since })
  const { data, error: gamesError, retry: retryGames } = useOpenings(filter)
  const saved = useSaved(walk.visit)
  const { overview, error, retry } = useOverview(
    filter.replace('/api/openings', '/api/repertoire'),
    saved.version,
  )
  const look = useWalkEval(walk, data)
  const others = useOthers(fen, type)
  const { position, showLines, live } = look

  const key = positionOf(fen)
  const myMove = myTurn ? saved.moves?.[key] : undefined
  const covered = overview?.replies[key] ?? []
  const open = (next: string[]) => go(next, next.length)

  const arrows: BoardArrow[] = []
  const best = showLines ? live.result?.lines[0]?.move : undefined
  if (best && best !== myMove) arrows.push({ uci: best, color: 'best' })
  if (myMove) arrows.push({ uci: myMove, color: 'primary' })

  const often = overview?.gaps.filter(({ games }) => games > 1) ?? []
  const nextGap = often[(often.findIndex((gap) => gap.line.join('-') === here) + 1) % often.length]

  function details() {
    const problem = (!data && gamesError) || (!overview && error)
    if (problem) {
      return (
        <div className="empty">
          <p className="error" role="alert">{problem}</p>
          <button type="button" onClick={() => { retry(); retryGames() }}>Try again</button>
        </div>
      )
    }
    if (!data || !overview) {
      return <div className="loading openings-loading" aria-busy="true" aria-label="Loading your repertoire" />
    }
    const stockfish = showLines && (
      <section>
        <LiveLines live={live} fen={fen} orientation={side} onPlay={play} />
      </section>
    )
    const replies = !myTurn && saved.moves && (
      <Replies
        fen={fen}
        ply={at + 1}
        position={position}
        covered={covered}
        moves={saved.moves}
        others={others}
        onPlay={(uci) => play([uci])}
      />
    )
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
    // There is something to drill with a saved move here, just before, or after a reply.
    const last = at > 0 ? saved.moves?.[positionOf(steps[at - 2]?.fen ?? START)] : undefined
    const drill = (myMove || covered.length > 0 || (last && last === step?.uci)) && (
      <a className="drill-link" href={`#/drills${filterOf(color, walk.moves)}`}>
        {at ? 'Drill this line' : 'Drill these moves'}
      </a>
    )
    if (at === 0) {
      const empty = overview.moves === 0
      const suggestions = (
        <Suggestions
          suggestions={overview.suggestions}
          color={color}
          empty={empty}
          saved={saved}
          onOpen={open}
        />
      )
      return (
        <>
          <h1>My repertoire as {color === 'white' ? 'White' : 'Black'}</h1>
          {empty ? (
            <p className="muted">
              No moves saved yet. {overview.suggestions.length > 0 && 'Add some from your games below, or play'}
              {!overview.suggestions.length && 'Play'} your lines on the board and save each move.
            </p>
          ) : (
            <Standing overview={overview} />
          )}
          {drill}
          {notices}
          {empty ? <SavedNote saved={saved} /> : <MyMove walk={walk} saved={saved} main />}
          {stockfish}
          {empty && suggestions}
          {!empty && replies}
          <GapList gaps={overview.gaps} onOpen={open} />
          {!empty && <UnmetList color={color} others={others} version={saved.version} onOpen={open} />}
          <SlipList slips={overview.slips} onOpen={open} />
          <YourOpenings openings={overview.openings} onOpen={open} />
          {!empty && suggestions}
          <Aside positions={overview.aside} saved={saved} />
          <PgnTools key={color} color={color} moves={overview.moves} saved={saved} />
        </>
      )
    }
    // Off the played lines, the last position that has a name.
    const name = steps
      .slice(0, at)
      .map((move) => data.positions[positionOf(move.fen)]?.name)
      .findLast(Boolean)
    const visits = [...overview.slips, ...overview.gaps].find((row) => row.line.join('-') === here)?.visits
    return (
      <>
        <h1>{name ?? 'Unnamed opening'}</h1>
        <Path steps={steps} at={at} onGo={(to) => go(line, to)} />
        {notices}
        <MyMove walk={walk} saved={saved} main />
        {drill}
        {stockfish}
        {replies}
        {myTurn && (
          <MovesHere
            moves={position?.moves ?? []}
            ply={at + 1}
            mine
            color={color}
            others={others}
            onPlay={(uci) => play([uci])}
          />
        )}
        {visits && <GamesLeft data={data} visits={visits} />}
      </>
    )
  }

  const before = at > 0 ? data?.positions[positionOf(steps[at - 2]?.fen ?? START)] : undefined
  return (
    <WalkLayout
      walk={walk}
      look={look}
      data={data}
      label={before?.moves.find((move) => move.uci === step?.uci)?.label ?? null}
      arrows={arrows}
      next={myMove ?? position?.moves[0]?.uci ?? covered[0]?.uci}
      action={
        <button
          type="button"
          className="go quiet"
          title="The next reply from your games that has no answer"
          disabled={!nextGap}
          onClick={() => nextGap && open(nextGap.line)}
        >
          {nextGap ? 'Next gap' : 'No gaps'}
        </button>
      }
    >
      {details()}
    </WalkLayout>
  )
}
