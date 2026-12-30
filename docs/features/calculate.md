# Calculate

`#/calculate`, opened from Train. A hard position from my games. The board stands still while I work it
out in my head. I write down the moves worth considering, my whole line with the opponent's replies, and
who is better at the end. Then Stockfish checks the line and shows the first place where it breaks.

## Is it worth it?
Puzzles stop me at the first move, and moving the pieces does part of the work. Strong players and coaches
keep naming the same training: hard positions, no moving the pieces, no engine until the line is written
down. Nobody has tested it on players like me, so that's advice and not proof.

I tried the first 4 positions it found and got none of them.

## Which positions are hard?
Stockfish looks at a position once, and what it thought at each depth says how hard it was:
- **A quick look misses it:** at depths 2 to 8 it mostly prefers another move, and a right one only takes
  over at depth 8 or later.
- **One or two right moves:** within 5 win % points of the best, like a puzzle.
- **A real choice:** not in check, 10 or more legal moves, and not just taking the piece that moved.
- **Not decided:** 25-90% with the best move. From move 8 on.

On a sample of 210 positions (70 mistakes, 70 long thinks, 70 others) 7 passed: 4, 1 and 2 of them. So
good moves come up too, and being asked doesn't always say the game went wrong there.

A stricter version (the third-best move 10 behind, and a natural move that fails) left 2 of the 7. It
threw out three of the four I had failed, so it isn't used.

## Finding them
- The worker does it when no game waits, newest games first, one side of one game at a time. Only its first
  process, like the opponents' openings. Stopping in the middle repeats that one game.
- It's slow: 6 lines to depth 18. It gives up at depth 12 or 14 when it's clear that many moves are fine or
  the answer was seen at once. On the sample that ended 4 in 10 early or more and lost none of the 7.
  One 36-move game took about 2.5 minutes on a busy laptop, and about every second game has a position.
- `hard_searches` remembers which games were searched, `hard_positions` has what was found with 6 moves.

## Checking a line
- **The first move** is judged like a puzzle: within 5 points of the best.
- **Later moves, both sides,** break the line when they give away 10 or more. For the opponent's moves that
  means I expected a reply that was too kind, which is the most useful thing it can say.
- It stops at the first break. What comes after it, and how I judged the end, mean nothing then.
- **The end:** winning, better, even, worse or losing, with the borders of `standing()` in `words.ts`. Within
  5 points of a border both are right.
- **Stopped early:** there was still a decision with one answer (`lines.worth_asking`).
- **Moves I never wrote down** are only named if they were right.
- Each position gets up to 3 seconds, so a line of 4 moves took 12 seconds on a busy laptop.

## Decisions
- **Typing, not dragging.** Dragging would need the pieces to move.
- Nothing says beforehand whether the game went wrong there. The clock isn't shown, since low time hints at it.
- Only the first try is saved, and each position comes once. "Show answer" counts as a try without a line.
- It never touches the puzzle schedule. Mistakes I already tried as a puzzle are left out. The other way
  around, an answer here can spoil a puzzle, like a review does.
- What I typed survives a reload (`drafts.ts`), for the latest position.

## Left out
- **A step in today's session.** One position can take 10 to 15 minutes, which is all of it.
- **Lichess's hard puzzles and master games.** My own games have enough for now.
- **Naming the kind of position** (attack, defence). It would be a hint, and the rules for it are shaky.
- **Grades per skill.** There aren't enough tries to say anything.

## Next: blind review
Stepping through a game with everything hidden, marking where I think it went wrong, and comparing that
with Stockfish. Finding the critical moment is a skill of its own, and a review gives it away today. It can
use the same form and `grading.py`.
