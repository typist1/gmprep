# Tactic tags

Names the tactic a mistake missed or allowed: "In the game you missed a fork: Ne8+ attacks the king
and the rook." It shows with the answer in puzzles and reviews. Insights counts them, and each kind
is a puzzle set.

## Is it worth it?
Yes, but it's smaller than it sounds. In my first 310 puzzles:

| | Puzzles |
|---|---|
| Missed a tactic | 14 |
| Allowed one | 34 |
| No tag | 262 |

So 15% get a tag. In two out of three puzzles the saved lines never differ by a piece or a mate, so
there is no tactic to name. About 100 do differ, and half of those get one. The rest win their piece
in a way without a simple name, or too late in the line to be sure.

The sets are small for now: 15 free pieces, 9 forks, 9 mates, 6 discovered attacks, 5 pins and
skewers, 4 with a removed defender. They grow with every import.

## When a tag counts
- **Missed** is read from the best line, **allowed** from the punishing line. A mistake can have both.
- The line has to win 2 or more points (a rook for a knight, or more) or end in mate.
- The two lines have to end 2 or more points apart. If the tactic worked either way, it isn't why
  the move was bad.
- The lead is measured after the other side has answered, so half a trade doesn't count. Taking back
  doesn't either.
- The first move in the line that fits gets the tag, and the simplest kind wins.
- Winning only a pawn is never tagged.

## The kinds
Each one also needs the line to show the piece being taken.

| Kind | What has to be true |
|---|---|
| Free piece | The first move takes a piece, and counting every recapture on that square it wins 2+ |
| Fork | One piece newly attacks two pieces worth taking, and takes one |
| Pin | It pins a piece and wins it, attacks one pinned to the king, or takes something only pinned pieces protect |
| Skewer | It attacks a piece that moves away, and takes the one behind |
| Discovered attack | It moves out of the way of another piece, which takes what it now attacks, or checks |
| Removing the defender | It takes the only protector, or pulls it away by making it recapture |
| Trapped piece | It attacks a piece that wasn't in danger, and every move of that piece loses it |
| Mate in 3 or less | The line ends in checkmate. Back rank mate if the king's own pieces shut it in |
| Promotion | A pawn promotes and the new piece survives |

## How precise it is
I checked every tag on my mistakes against the board and the line, inaccuracies included: 61 of 61
are true. That's few for the rare kinds, so I also checked about 110 from moves really played in my
games.

| Kind | On my mistakes | From played moves |
|---|---|---|
| Free piece | 18 | 16 |
| Mate | 14 | |
| Fork | 10 | 16 |
| Discovered attack | 7 | 16 |
| Removing the defender | 4 | 3 |
| Pin | 3 | 20 |
| Skewer | 2 | 9 |
| Trapped piece | 2 | 14 |
| Promotion | 1 | 16 |

Played moves showed two mistakes in the rules, both fixed: a piece that was already lost was called
trapped, and a queen pinned along a line was said to be unable to take back along it. No kind had to
be dropped. Each board was read once, by Claude, so "all true" means no error found, not that there
can't be any.

## Insights
- The section only has plain counts. Some kinds come up more in everyone's games, so the page says a
  high count isn't a weakness, and the section never leads.
- Missed and allowed can't be compared either: I can only miss a tactic after my opponent slips.
- **How often I found one** can only be said for two kinds. A good move has no saved line, only
  Stockfish's first move. That is enough for a piece that is free to take (29 of 32) and for a mate
  in 3 or less (27 of 36). Forks and the rest would need a line. It takes 20 chances to be shown.
- "Found" for a free piece means any good move, and leaves out positions that were already decided,
  where nearly every move counts as good. For a mate it means a forced mate was still there after.

## Technical choices
- **Nothing is stored,** so there's no migration and a better rule works for old games at once.
- 492 mistakes take about 0.5 seconds the first time and then stay in memory. A few thousand would
  take a few seconds once after each restart.
- For free pieces the database first picks the moves where Stockfish takes a piece, by reading the
  square from the FEN. Otherwise every position would be sent on each visit.
- The definitions are the well-known ones. Lichess's tagger is AGPL, so no code comes from it.

## Left out
- Free pawns, zwischenzugs, sacrifices, overloading and attacks on the king: hard to tell from the
  saved lines without guessing.
- Forced mates longer than the saved line. The review already says there was one.
- One set each for missed and allowed. They'd be tiny, and it's the same pattern to learn.
