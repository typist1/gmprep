# Endgame trainer

I play endgames with 7 pieces or fewer against Lichess's tablebase, which knows the result of every
move. A move that gives the result away is stopped right there, with what punishes it, and I try
again. The page is `#/endgames`, opened from Train.
Code: `backend/app/features/endgames/`, `frontend/src/features/endgames/`.

## Is it worth it?
Yes, as a mix of two kinds. My own games alone are too few.

**From my games.** Of 300 games, 44 got down to 7 pieces. The tablebase looked at the first of my
moves in them and every move that cost 5+ win % points, 71 positions:
- In **8 games I gave the result away**, 10 times in all: 5 wins became a draw and 5 draws became a
  loss. I had 3 to 22 seconds left. That's 1 in 40 games, about 1 every two days.
- All 10 were blunders for Stockfish too. A result given away by a move that Stockfish called good
  would be missed. I didn't look for those one by one, but no game's end hints at one.
- Stockfish's labels alone aren't enough: 14 other moves had one too and changed nothing.

**The ones to know.** 22 positions from standard theory: pawns, rooks (Lucena, Philidor, Vancura), queen
against a pawn, and minor pieces. They fit my games: two of the 8 were rook and bishop against a rook,
and three more were rook endings with a pawn close to queening.

**What it adds to "Play it out":** that one starts from clearly winning positions with any number of
pieces, judged by a half-second search. This one has draws to hold, and its verdict is certain.

## Playing
- **A wrong move is told at once**, with the reply that punishes it. Playing on from a lost position
  teaches nothing, and the tablebase knows the exact move. "Show move" says what keeps the result.
- **The first wrong move, or "Show move", makes it a miss.** I can still finish it.
- **Any move that keeps the result is right,** also a slow one. Going in circles ends by repetition,
  which gives a win away.
- **The other side:** when it's lost, the move that delays mate the longest (known up to 5 pieces,
  else Lichess's own order). In a drawn position the tablebase finds all drawing moves equal, so
  Stockfish picks among them, avoiding ones that repeat. Without Stockfish it's any of them.
- **It ends** at checkmate, when only the king is left against a queen or rook, by the draw rules,
  after 15 moves of holding a draw, or after 40 of a win.
- **50-move rule:** the counter starts at 0 at every position. A win that needs too long
  ("cursed") counts as a draw, and a loss saved by the rule ("blessed") as a draw too.

An exercise from my game starts at the move that first gave the result away. The page says so, but not
which move it was until I play it again.

## Lichess's tablebase
- `https://tablebase.lichess.ovh/standard?fen=...`, no account needed. One request at a time, a
  second apart, and none for a minute after a 429. Only positions are sent.
- Answers never change, so `tablebase_positions` keeps them for good, for all users.
- My moves with a label other than good are looked up when I open the page, one by one.
- **When it can't be reached** the page says so and keeps my move to send again. Nothing is saved.
  **Stockfish doesn't step in:** it would call some drawn positions winning, and then the page would
  say I gave away something that was never there. "Play it out" works without a connection.

## Coming back
`endgame_tries` has the first try of each day, by starting position. When it comes back is worked out from
those, not stored: the next day after a miss, then after 7, 30 and 90 days. Tries before it's due
don't change that. Due ones come first, then new ones from my games, then the ones to know in order.

In today's session it's 3 endgames, about 5 minutes, once a week, in place of the lost game to review.
Only once I've tried one on an earlier day, since most aren't from my games.

## The known positions
The positions and the words are ours, from general theory. Each was checked with the
tablebase, and `backend/tests/endgame_facts.json` has its answers. A test compares them.
Two of the first ideas were wrong (a "winning" cut-off king was a draw, for example), so never
add one without checking.

## Left out
- **Downloading tablebases.** 5 pieces are about 1 GB, 7 are terabytes.
- **Bishop and knight mate, rook and bishop to win, queen against rook.** Long, rare and not worth it yet.
- **Positions with 8 or more pieces.** Nothing is certain there.
- **A clock.** I had seconds left in the real games, but knowing the moves comes first.
