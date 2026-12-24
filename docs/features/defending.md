# Defending

Insights has a "Defending" section: how many clearly lost games I saved, and a button to practice my
mistakes from worse positions (30% or less). Nothing else was built.

## What the data shows
From my 300 games, 284 of them analyzed and 100 of those fully checked:
- In 127 games I was at 20% or less **on one of my own turns**. I saved 21 of them: 19 wins and 2 draws,
  and 9 of the wins were on time.
- Counting the moment after my own move as well gives 39 saved. In those extra 18 I blundered and the
  opponent missed it right away. That isn't defending, so the page only counts my turns.
- Insights only uses the fully checked games: 5 saved of 47. This grows as the worker gets on.
- The puzzles already had 28 mistakes from 10-30%, all of them new to me. In about a third the second
  best move is much worse too, so there is one real defence to find. About 28 per 100 checked games.

So the practice existed but was lost among 310 puzzles, and one named set is enough.

## Decisions
- **30% or less** is the mirror of "winning positions" (70% or more). `is_puzzle` already leaves out
  everything under 10%, where hardly any move still matters.
- **No rates or comparison.** At 20% I can lose 20 points at most, so mistakes are rarer there by the way
  they're counted. A bar next to even positions would say I defend well, and that would be false.
- **It never leads the page,** for the same reason.
- **The set is called "from Insights" until answered,** since knowing I'm worse is a hint.
- The best defence here is Stockfish's: the move that keeps the most. It isn't always the one that is
  hardest for a person to meet, and nothing in the data can show that one.

## Playing it out: no
"Play it out" could start from a worse position, with holding on as the goal. I tried it: Stockfish
limited to 2200, about my rating, defended against full strength in 14 positions from my games, for at
most 40 moves.

| Start | Tried | Held | Moves until lost |
|---|---|---|---|
| 20-32% | 7 | 0 | 5 to 14 |
| 32-42% | 7 | 0 | 4 to 24 |

None was held, not even the slightly worse ones, and none got back to even. An exercise I lose every time
teaches nothing. A weaker opponent would make it possible, but then I'd be waiting for random engine
blunders, which isn't how people go wrong. Endgames that can really be held are in the endgame trainer.
