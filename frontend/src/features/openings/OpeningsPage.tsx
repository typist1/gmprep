import { useState } from 'react'
import type { BoardArrow } from '../../components/Board'
import { LiveLines } from '../../components/LiveLines'
import { MAX_PLY, START, moveNumber, positionOf } from '../../lib/walk'
import { MovesHere } from '../explorer/parts'
import { useOthers } from '../explorer/useOthers'
import { practiceLink } from '../puzzles/filter'
import { MyMove } from '../repertoire/MyMove'
import { useSaved } from '../repertoire/useSaved'
import { openingsPath } from './api'
import { leftAt } from './leftAt'
import { GamesHere, OpeningList, Path, RepeatHere, RepeatList, Summary } from './parts'
import { useOpenings } from './useOpenings'
import { useWalk, useWalkEval } from './useWalk'
import { WalkLayout } from './WalkLayout'
import './openings.css'

/** The user's own openings. */
export function OpeningsPage() {
  const walk = useWalk('openings')
  const { color, type, since, cut, side, line, at, steps, moves, step, fen, myTurn, go, play } = walk
  const [revealed, setRevealed] = useState(-1) // the visit whose better move is shown
  const { data, error, retry } = useOpenings(openingsPath({ color, timeClass: type, since }))
  const look = useWalkEval(walk, data)
  const { position, showLines, live } = look
  const saved = useSaved(walk.visit)
  const others = useOthers(fen, type)
  const before = at > 0 ? data?.positions[positionOf(steps[at - 2]?.fen ?? START)] : undefined
  const played = before?.moves.find((move) => move.uci === step?.uci)

  const showBetter = !!position?.better && revealed === walk.visit
  const arrows: BoardArrow[] = []
  if (showLines) {
    if (live.result?.lines.length) arrows.push({ uci: live.result.lines[0].move, color: 'best' })
  } else if (showBetter) {
    arrows.push({ uci: position.better!.line[0], color: 'best' })
  }

  function details() {
    if (error && !data) {
      return (
        <div className="empty">
          <p className="error" role="alert">{error}</p>
          <button type="button" onClick={retry}>Try again</button>
        </div>
      )
    }
    if (!data) return <div className="loading openings-loading" aria-busy="true" aria-label="Loading openings" />
    if (data.all_games === 0) {
      return (
        <div className="empty">
          <p>No games yet. Import some from Chess.com or Lichess.</p>
          <a href="#/">Go to your games</a>
        </div>
      )
    }
    if (data.total === 0) {
      return (
        <div className="empty">
          <p>You have no games as {color === 'white' ? 'White' : 'Black'} that match this.</p>
          {(type || walk.days) && (
            <button type="button" onClick={() => walk.change({ type: null, days: null })}>
              Clear filters
            </button>
          )}
        </div>
      )
    }
    const movesHere = (
      <MovesHere
        moves={position?.moves ?? []}
        ply={at + 1}
        mine={myTurn}
        color={color}
        others={others}
        onPlay={(uci) => play([uci])}
      />
    )
    const path = <Path steps={steps} at={at} onGo={(to) => go(line, to)} />
    if (!position) {
      const left = leftAt(data, [START, ...steps.map((move) => move.fen)], moves)
      const from = left.move
      const name = from && `${moveNumber(left.at + 1)}${from.san}`
      let text = 'None of your games went this way.'
      if (from?.games === 1) text = `Only one of your games had ${name}.`
      else if (from && at >= MAX_PLY) text = 'This page stops after move 15.'
      else if (from) text = 'Too few of your games went on from here.'
      return (
        <>
          <h1>{from ? 'The end of your games here' : 'New territory'}</h1>
          {path}
          <p className="muted">{text}</p>
          <MyMove walk={walk} saved={saved} />
          {from && <GamesHere data={data} visits={[[from.newest, left.at + 1]]} title="The newest one" />}
          <section>
            <LiveLines live={live} fen={fen} orientation={side} onPlay={play} />
          </section>
          {movesHere}
        </>
      )
    }
    return (
      <>
        <h1>{at === 0 ? `Your games as ${color === 'white' ? 'White' : 'Black'}` : (position.name ?? 'Unnamed opening')}</h1>
        {at > 0 && path}
        <Summary results={position} />
        {cut && (
          <p className="muted" role="status">
            The address had a move that can't be played, so the line stops here.
          </p>
        )}
        {error && <p className="error" role="alert">{error}</p>}
        {showLines && (
          <section>
            <LiveLines live={live} fen={fen} orientation={side} onPlay={play} />
          </section>
        )}
        {at === 0 && (
          <>
            <OpeningList openings={data.openings} onOpen={(next) => go(next, next.length)} />
            <RepeatList repeats={data.repeats} onOpen={(next) => go(next, next.length)} />
          </>
        )}
        {at > 0 && <MyMove walk={walk} saved={saved} />}
        {myTurn && at > 0 && (
          <RepeatHere
            position={position}
            fen={fen}
            orientation={side}
            shown={showBetter}
            onShow={() => setRevealed(walk.visit)}
            onPlay={play}
          />
        )}
        {movesHere}
        {at > 0 && <GamesHere key={walk.here} data={data} visits={position.visits} title="Games from here" />}
      </>
    )
  }

  const puzzles = position?.puzzles ?? 0
  const practice = practiceLink({
    color,
    time_class: type ?? undefined,
    since: since ?? undefined,
    position: positionOf(fen),
    max_ply: String(MAX_PLY),
  })

  return (
    <WalkLayout
      walk={walk}
      look={look}
      data={data}
      label={played?.label ?? null}
      arrows={arrows}
      next={position?.moves[0]?.uci}
      action={
        <button
          type="button"
          className="go"
          title="Puzzles from games that went through this position, up to move 15"
          disabled={!puzzles}
          onClick={() => (location.hash = practice)}
        >
          {puzzles === 0 ? 'No puzzles here' : puzzles === 1 ? 'Practice this one' : `Practice these ${puzzles}`}
        </button>
      }
    >
      {details()}
    </WalkLayout>
  )
}
