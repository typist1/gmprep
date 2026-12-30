# Opponent prep

Type a username, pick the right player, and see where they go wrong in the opening, what they
play, and where that meets my own openings. Code: `backend/app/features/opponents/`, `frontend/src/features/opponents/`, page `#/opponents`.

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

## Finding the player
- Typing a name looks it up on both sites after 0.4 seconds: picture, title, ratings and when they
  were last seen. Chess.com only has the exact name. Lichess adds up to 4 that start with it, and
  the page says so when none is exact. Lichess has no profile pictures, only small icons.
- So names now go to both sites while typing, not only after pressing a button.
- Enter only picks someone if exactly one site has the name.

## Getting ready takes two steps
1. **Their games**, in a thread of the server. The sites don't say how many there are, so the bar
   goes by how far back in the year it is. A restart of the server loses this step.
2. **Their openings**, in the worker, which saves every 5 seconds and continues after a restart.

I can leave the page. How far it is only shows on the opponent pages. Everywhere, a note in the
corner says when it's ready or that it failed, also after closing the tab, since `useWaiting.ts` remembers who I'm waiting for in the browser. If
nothing moves for 45 seconds during step 2, it says the worker isn't running.

## Checking their openings
For 304 games with 7,222 different positions, everything at pass 1 depth would take half an hour.
Only 522 positions came up twice or more. So:

| What | First look | If it looks bad |
|---|---|---|
| Moves they played 2+ times | depth 14, 5+ points lost | again at depth 18 |
| Every move in their newest 60 games per color | depth 10, 10+ points lost | again at depth 14 |

That took 7 minutes on this Mac while other things were running. It found 4 repeated bad moves
with Black, one of them played 5 of 6 times, none with White, and a mistake or blunder in 40 of
the 120 newest games. A strong player repeats few bad moves, so the page also lists the single ones.

- Nothing counts in a position that was already lost or is still won, like for puzzles.
- **Order:** how often it comes up if I play for it, times what it costs them.
- Tactics use `motifs.py` and are plain counts, with the same warning as in Insights.
- No migration: the results are fields of each game in `opponents.games`.

## The page
In this order, for the color I'll have:
1. **Where they go wrong:** bad moves they repeat, how to get there, and whether my own moves
   lead there. On the board it shows how to punish it.
2. What they answer to my first move, or what they open with.
3. The most likely start: my moves against their most common replies.
4. **What to get ready:** follows my moves (saved, or else the usual one the repertoire would
   suggest) through what they reply, and lists where I have no answer or went wrong 2+ times.
   Saving a move there takes it off the list and shows what comes next.
5. Mistakes in their newest games, and the tactics they missed or allowed.
6. Moves they only started playing lately, and my own games against them.
7. Their moves and openings with results, and how many losses were on time per game type.

Decisions:
- **"About 1 in 4 games"** multiplies how often they chose each reply on the way. Each step counts
  one extra game for a move they haven't shown yet, so 3 out of 3 isn't a certainty. Under 3 of
  their games in a position says nothing, and the list always says how many there were.
- **A new move** means at least 40 points more often in the last 10 games of one game type than
  before, with less than a 1 in 200 chance of being luck. None showed up in either set of games.
- The filters are for their games. Mine always all count: I know an opening whatever I played it in.
- It is the openings page's board, address and keys (`useWalk`, `WalkLayout`), with the same
  "make this my move" button as the repertoire.
- Live Stockfish looks at the position on the board. The saved check is from the worker.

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
- Only their username goes to the sites. The names of the people they played aren't kept.

## Left out
- Judging every move of every game, or anything after move 15. It would take hours.
- How much time they use in the opening. The clocks aren't kept.
- Updating by itself. A match is a moment, so there's a button.
- A link from a review to prepare for a rematch. Easy to add later.
