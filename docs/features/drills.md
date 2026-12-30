# Opening drills

Asks for the moves of my repertoire along their lines, spaced out over time. `#/drills`, a practice
mode under Train and a short step of the daily session.
Code: `backend/app/features/drills.py`, `frontend/src/features/drills/`. It gets its positions from
`repertoire.cards()` (`repertoire.md`).

## Is it worth it?
Yes, but most of the repertoire doesn't need it. I accepted everything the repertoire suggests from
my 300 games (67 moves) and looked at how often I played the saved move:

| Right in a row in games before | Right the next time, White | Black |
|---|---|---|
| 0 | 22 of 32 | 34 of 51 |
| 1 | 52 of 60 | 36 of 49 |
| 2 | 46 of 50 | 31 of 36 |
| 3 to 5 | 84 of 90 | 61 of 66 |
| 6 or more | 301 of 306 | 129 of 134 |

So games say clearly what I know. A drill that ignored them would mostly ask moves I play every day.

The lines came from the same games, which makes that table look better than it is. So I also built
them only from the games before December 18 and followed the next 6 days. Moves the schedule called
known were right in 115 of 121 cases, and due ones in 15 of 20. That's a small sample, and it assumes
I drill what is due each day and get it right, but it separates them.

## When a move comes back
- **Nothing about it is stored.** `drill_tries` keeps the first try of each day, and `remember()`
  works out the rest from those tries and from my games. So a new game counts by itself, and
  nothing can overwrite the history. The page never says a drill happened when it was a game.
- **Right:** 3, 7, 21, 60, then 180 days. The first three are the puzzles' steps. Known opening
  moves need the longer ones, or they'd come back every 3 weeks forever.
- **It only counts once it's due.** 20 games in a day are one review, not 20.
- **Wrong always counts,** even before it's due. After a drill the move comes back the next day.
  After a game it's asked the same day, because nobody has gone over it yet.
- **New** means never played right, in a game or here. New moves are shown first, asked right
  after, and come back the next day whatever happened, since repeating what I just saw proves little.
- Starting at 1 day instead of 3 was no better at telling known from due (24 of 30 due ones were
  right) and asked about 1.6 times as much.
- Games without a date can't be put in order, and in daily games I can look my moves up. Neither counts.
- Playing something else before I chose the move counts as wrong too. It isn't a mistake, but it
  does say what I'd play now. The page only says what I played, never that it was wrong.

What it means for 67 moves over 60 days, if I get everything right and play no more games:
132 questions with my games counted, 268 without.

## How much at a time
- **10 moves at a time, 5 new ones a day.** After accepting everything, 17 are due on the first day
  and none are new, because I play them all already. In the 6 days I followed it was 2 to 9 a day.
  New ones come from imported lines and answers to gaps, where 5 a day turns 60 into 12 days.
- Due moves come first, the least known first. New ones go by how many games met them.
- The session step is the same 10, about 2 minutes, and only there if something is due or new.
  Moves drilled anywhere today count for it.
- "Keep going" and "Drill more anyway" go past the limits. So does choosing a line, since I asked for it.

## How it's played
- **Along a line, but only as much as needed.** A position out of nowhere is confusing, and every
  line from move 1 asks the same first moves forever. So the moves I know play by themselves
  (0.25 seconds each), and the board stops where a move is due.
- Lines with the same start are one line until they split. Each move is asked once. The next line
  starts where it differs from the last one, and at most 8 moves are played before a question.
- **After a miss** the blue arrow shows my move and I play it to go on. It's asked again at the end
  until I get it. Those extra tries aren't saved.
- **"Good move, but yours is exd5"** comes from the labels and best moves of my analyzed games in
  that position. Nothing is searched, so a good move that never came up is only called not mine.
- If my newest game there went another way, the answer links to it.
- `N` or Enter goes on, `F` flips.

## Risks
- **The answer is in the page.** The repertoire is mine and readable anyway, and it makes the board
  answer at once. The server still decides whether a try was right.
- **A move changed in another tab.** The page sends the move it asked for, and the server refuses it
  if that isn't the saved one anymore.
- **A failed save** keeps the answer and offers "Save again". Without that the session would ask it again.
- **Speed.** The step adds about 0.2 seconds to the Train page with 300 games, because all of my
  games are read for each color. If that grows, store the first four FEN fields in `moves`.

## Left out
- Asking what the opponent plays, and explanations of why a move is good.
- A clock. Knowing the move comes first.
- A list of how well each move is known. The repertoire page already shows where games went wrong.
