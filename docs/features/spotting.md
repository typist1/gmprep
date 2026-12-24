# Is it safe?

`#/spot`, opened from Train. Ten moves I played in my games, shown just before I play them. About half
allowed a tactic. I say whether the move is safe. If I say it isn't, I play my opponent's reply that
punishes it.

## Is it worth it?
The first idea, "is there a tactic for me here?", isn't. **What my opponent can do** is.

- I allowed far more tactics (34 puzzles) than I missed (14), and nothing in Train asks about the
  opponent's reply. Puzzles and Decide now both ask for my own best move.
- Puzzles say something is wrong. Decide now doesn't, but it only shows whether my move was good, not
  whether I saw the danger.
- **"Nothing here for you" can't be promised.** A good move only has Stockfish's first choice saved, so a
  quiet position could still have a tactic that I'd be told isn't there. "This move is safe" can be:
  pass 1 has the eval before and after it, and if hardly anything was lost, no reply hurts.

I haven't tried it for real yet, so whether it helps in games isn't known.

## The moves
Measured on 284 analyzed games, 100 of them fully checked:

| | Moves |
|---|---|
| Unsafe | 28, from 24 games |
| Good moves to pick safe ones from | thousands |

That's about 5 rounds now and about 1 unsafe move in every 4 games after that.

- **Unsafe:** a mistake or blunder where `motifs.py` names a tactic it allowed. Those tags were checked by
  hand. Bad moves without one are never asked, since there's no short answer to why.
- **Not from a lost position** (under 20 win %). Nearly every move left from there was an unsafe one.
- **Not if I tried its puzzle,** because that already showed the punishment.
- **Safe:** lost under 2 points, from move 6 on, and the eval agrees with the pieces on the board. Without
  that last rule, moves count as good while a piece is lost anyway.

## Can "safe" be trusted?
- I checked 60 with Stockfish at depth 18, and 17 more after changing the rule for trades. None lost 5
  points or more.
- If I say a safe move is unsafe, my reply is checked at pass 2 depth. If it really hurts, I'm right and the
  move is saved as unsafe.

## Can it be guessed?
The first version could. My unsafe moves gave the opponent a check 87% of the time and other good moves 41%.
So each safe move is the most similar one to an unsafe move in the round: checks and captures the opponent
has, the kind of move, the phase and how the game stood.

In 25 rounds, the best of the simple rules I tried ("say unsafe if there's a check", "if a piece can be
taken", "if I'm worse", "if it's late") was right 55% of the time. Guessing gives 50%.

A round has 4, 5 or 6 unsafe moves, so counting doesn't give the last ones away. With fewer than 6 left
there's no round. The clock isn't shown, since low time hints at a bad move.

## Scoring
- Missing a danger and fearing one that isn't there are both wrong, and are counted apart. So is saying
  "unsafe" with a reply that isn't the reason.
- Any reply counts that leaves the move a mistake (10 points), not only the best one. Seeing a real danger is
  what matters. The page then says there was something stronger.
- The page only gives counts. Half the moves here are unsafe and far fewer are in a game, so it never says how
  often I miss things in games.

## Technical choices
- `spot_tries` has one row per move, first try only. It keeps what the answer was, since a deeper analysis can
  change it. It counts for the streak and for practice in Progress, never for the puzzle schedule.
- The answer shows the punishing line but not the better move, which is still a puzzle.
- A round takes about 1 to 3 seconds to load the first time after a restart, then under 1.

## Left out
- **A step in today's session.** Four things already take turns there, and at 1 new unsafe move in 4 games it
  would run out. Worth another look once I've used it.
- **A clock.** The habit comes first, and Decide now has one.
- **Bringing missed ones back.** The same mistake is also a puzzle, and those come back.
- **Finding my own tactics,** for the reason above.
