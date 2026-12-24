# Puzzles that go on

After a right first move, some puzzles go on: the opponent answers and I find the next move, up to
3 moves. The others still end after one move.

## Is it worth it?
Yes, but only for some puzzles. I took 110 of my 310 puzzles, played the best move and
the best reply, and let Stockfish compare the next two best moves at depth 18:

| Moves to find | Puzzles |
|---|---|
| 1 | 91 |
| 2 | 12 |
| 3 | 7 |

So about 1 in 6 goes on. By hand they look like real puzzles: a queen sacrifice whose point is a
back rank mate, a knight sacrifice on f7 that only works because of a quiet pawn push, pawn
breakthroughs and "only move" defenses. In the other five out of six, several next moves are fine
and asking would be guessing.

## Which ones go on
The next move is asked when all of these are true:
- **There's one answer:** the second-best move is 10 or more win % points behind, so any other move
  would be a mistake by our own labels. This also leaves out positions that win anyway.
- **It isn't taking back** on the square where the opponent just took. 4 of 110 stopped there.
- **I'm not losing even with the best move** (25% or less). 3 of 110 stopped there.
- There's more than one legal move.

## When it's decided
Live, right after a right move. Saved lines have no second-best move for later positions, so they
can't tell.
- It works for every puzzle I already have, and for a good first move that isn't the top one.
- Saving it in pass 2 would mean analyzing hundreds of mistakes again on a busy laptop.
- The search stops at depth 12 if the two moves are under 5 points apart or over 25. Otherwise it
  goes to pass 2's depth, for 3 seconds at most.
  With the worker and other work running (load 15 on 2 cores), most puzzles that end took about
  half a second and the ones that go on up to 3 seconds.
- Stopping early costs something: on that busy laptop 5 of the 19 ended after one move. For the
  same reason a puzzle close to the limit can have another length the next time.
- The result stays in memory, so the next try or hint doesn't search again. After a restart it's
  searched again.
- If Stockfish is missing or busy, the puzzle ends after the right move, as before.

The opponent plays the first reply in Stockfish's line, which is its best defense at that depth.

## Decisions
- **A right first move and a wrong second one is a miss.** In these puzzles the first move only
  works because of the next, so without it the idea wasn't seen. Lichess and Chess.com do the same.
  The puzzle comes back tomorrow.
- **The schedule moves at the first miss, or when the whole line is found.** Leaving in the middle
  changes nothing, so the puzzle is still due. The session counts it as one puzzle.
- After a miss I try the same move again, not the whole line.
- **Nothing says beforehand that a puzzle goes on.** That would be a hint to look for a sacrifice.
  After the first move it can't be hidden, and then it only says there's one good move left.
- While a puzzle goes on, the server sends the opponent's reply and nothing else.
- A follow-up is judged like any puzzle: within 5 points of the best move. Two mates count the
  same, so when both exist the puzzle is already over.
- `attempts.line` has what was played before each try. Without it a second move would look like a
  try at the first position.
- The page sends the line so far, like in `playout.md`. The server judges each move but doesn't
  check that the earlier ones were right. Only my own history could be wrong.

## Session length
About 1 or 2 of the 8 puzzles get longer, by a move or two. That's roughly a minute more, so `SIZE`
stays 8.

## Left out
- Showing how many moves are left.
- Going on in the review's "find a better move". There the answer has the whole line right away.
- Playing a forced or obvious move for me to reach a hard one after it.
