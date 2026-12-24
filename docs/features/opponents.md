# Opponent prep

Type a username and see what they play, where that meets my own openings, and what to look at
before the game. Code: `backend/app/opponents/`, `frontend/src/opponents/`, page `#/opponents`.

**Worth it?** Yes, when I know who I'll play: a match, a league, a friend, a rematch. Not for the
online queue: of the opponents in my first 300 games, 276 came once and 12 twice.

## What the data can say
Checked on my 300 games and two months of a very well-known player who varies on purpose
(1,246 games), predicting the last third of the games from the ones before.

| | Me | Them |
|---|---|---|
| The move played most in a position (seen 3+ times) comes again | mostly 81 to 100% | 47 to 55% on move 1, then mostly 70 to 90% |
| Games still in such a position at their move 4, from the last 50 games | 28 to 52% | 4 to 6% |
| From more games | 100: 32 to 62% | 200: 21 to 28%, 400: 34 to 42% |

- **What someone plays is predictable, and more games reach deeper.** So this is the main thing.
- **Which opening they score badly in mostly isn't.** None with 10+ games was 2 standard errors
  below what the ratings suggest. Their worst opening in one half of the games, 0.19 to 0.32 points
  a game short, was 0.01 above to 0.10 short in the other half. So there is no "they are weak in"
  headline. An opening is only marked over 20+ games and 2 standard errors.

## The page
In this order, for the color I'll have:
1. What they answer to my first move, or what they open with.
2. The most likely start: my moves against their most common replies.
3. **What to get ready:** follows my moves (saved, or else the usual one the repertoire would
   suggest) through what they reply, and lists where I have no answer or went wrong 2+ times.
   Saving a move there takes it off the list and shows what comes next.
4. Moves they only started playing lately, and my own games against them.
5. Their moves and openings with results, and how many losses were on time per game type.

Decisions:
- **"About 1 in 4 games"** multiplies how often they chose each reply on the way. Each step counts
  one extra game for a move they haven't shown yet, so 3 out of 3 isn't a certainty. Under 3 of
  their games in a position says nothing, and the list always says how many there were.
- **A new move** means at least 40 points more often in the last 10 games of one game type than
  before, with less than a 1 in 200 chance of being luck. None showed up in either set of games.
- The filters are for their games. Mine always all count: I know an opening whatever I played it in.
- It is the openings page's board, address and keys (`useWalk`, `WalkLayout`), with the same
  "make this my move" button as the repertoire.
- Stockfish never runs over their games. Live Stockfish looks at the position on the board.

## Getting and keeping their games
- Up to 300 games per type (not daily) from the last year. A shared limit would let a lot of bullet
  push out the rapid games.
- Only the first 15 moves are read: 4 ms a game instead of the importer's 28. Chess.com sent a month
  of 600 games in 0.3 seconds, one month at a time. Lichess gets one request per type, one after the
  other.
- **One row per opponent with the games as JSON**, not rows in `games`: they can't be analyzed or
  end up in my games, puzzles, insights or openings. 300 games take 29 KB, 600 take 57 KB. An
  update replaces them all at once and a failed one changes nothing.
- Opening the page took 3 seconds for 600 games the first time and 0.3 after that, on a local
  database. The moves are kept in memory.
- Only their username goes to the site, and only when I press the button. The names of the people
  they played aren't kept.

## Left out
- Judging their mistakes. It needs Stockfish on hundreds of games.
- How much time they use in the opening. The clocks aren't kept.
- Updating by itself. A match is a moment, so there's a button.
- A link from a review to prepare for a rematch. Easy to add later.
