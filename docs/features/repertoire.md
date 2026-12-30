# My repertoire

The move I mean to play in each position, as White and as Black. With it, gmPrep can tell "I left
my line" from "the opponent surprised me", and the drills know what to ask.
Code: `backend/app/features/repertoire/`, `frontend/src/features/repertoire/`, page `#/repertoire` (a tab of Openings).

**Worth it?** Yes. I took everything it suggests from my 300 games and compared the same games:

| | White | Black |
|---|---|---|
| Suggested moves | 42 in 8 openings | 25 in 5 openings |
| Games I left first | 37 of 151 | 53 of 149 |
| Games the opponent left first | 54 | 48 |
| Games where the line ran out | 60 | 48 |
| Replies met twice or more without an answer | 27 | 30 |

So even against my own habits I'm the one who leaves in about 3 of 10 games.

## The model
- **One row per user and position** (first four FEN fields) with my move. The side to move is my
  color, so a move for the wrong side can't be stored. Transpositions share a row.
- **Exactly one move, not several.** A drill needs one right answer, and "did I leave my line?" needs
  one too. Trying another move means changing it, which one click undoes.
- **Lines and covered replies are worked out, not stored.** From the start: my saved move, then every
  reply that leads to a position where I have a move. A reply I met without one is a gap.
- **Changing a move** keeps what came after the old one, "set aside". It counts for nothing and
  comes back if I change back or reach it another way. The page offers to delete it.
- **Removing a move** also removes what only it led to. What another line still reaches stays.
- **Saving a line** makes all my moves on it mine. If that changes earlier ones, the page says which.
- The server checks every position and move with python-chess and stores its own spelling of them.
  Every change returns what was there before, which is what Undo saves again.

## The start from my games
Follows my games through replies met 3 times, and suggests the move I play most there if I played it
3 times, its label in the analyzed games is good and it costs under half a pawn. Other numbers I tried:

| Games per move, per reply, pawns | White | Black |
|---|---|---|
| 2, 2, 0.5 | 71 moves | 67 moves, many seen twice only |
| **3, 3, 0.5** | **42** | **25** |
| 4, 3, 0.5 | 29 | 21 |
| 3, 3, 0.3 | 33, drops main moves of my gambits | 25 |

- It passes over a usual move that is an inaccuracy and takes the next one that qualifies.
- Results only rule a move out under 35% over 20 or more games. Fewer say too little. In my games
  this never happened: the worst suggested move scored 38% in 13 games.
- Moves that aren't analyzed yet are never suggested. Nothing is saved until I press Add, per line
  or per opening. My saved moves come first, so later suggestions only extend them.

## Games against the lines
- First point where a game left: `me`, `opponent` (I have an answer to other replies there) or `end`
  (to none). An opponent who comes back by another move order never left.
- The lists on the page count by position, so they match the table on the board. One game can be in
  two rows. The numbers at the top count each game once.
- Older games count too, from before a move was saved. The period filter shows only recent ones.
- Only the first 15 moves are compared, like the openings page.

## PGN
Import and export with variations. On import the first move for me in a position counts, the ones I
already chose stay, and moves that could only follow a different choice are left out. The page says
how many. Moves up to 30 are read, and only games from the normal start.

## For the drills
`from app.features.repertoire import cards`, then `cards(conn, user_id, "white")` returns my positions in
line order: most common reply first, each line to its end, each position once.

    {"color", "position", "move", "san", "line", "name", "games"}

- `line` is the UCI moves from the start to the position, `games` how many of my games had it.
- **The key is `(user_id, position, move)`.** Store both in the drill table, without a foreign key to
  `repertoire`. Editing or removing other lines never touches it. A changed move is a new card, and
  changing back finds the old history again. `line`, `name` and `games` can change at any time.
- Only train what `cards` returns. History for a move that's set aside just waits.
- The first call takes about 0.3 seconds for 40 positions, later ones milliseconds (cached).

## Left out
- Several moves per position, notes on moves and named repertoires.
- Hiding a suggestion for good. They sit at the bottom once something is saved.
- Lines from books or other players. That is "Moves other players choose".
