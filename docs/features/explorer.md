# Moves other players choose

What masters, or players about as strong as me, play in a position, and which of their common
replies my repertoire has no answer to because I never met them.
Code: `backend/app/features/explorer.py`, `frontend/src/features/explorer/`, on the Openings and My repertoire pages.

**Worth it?** Yes, mostly for the repertoire. My 300 games give 42 positions for the opponent as
White, and 3 or fewer of my games reached 13 of them. My games can't say what is common there.
With four textbook lines after 1. e4 it put 2... Nc6 in the Sicilian (1 in 8 games) and the
Caro-Kann (1 in 12) near the top, which is right.

## State
| | Token | Tested |
|---|---|---|
| Masters | none needed | against the real service, 24 Dec 2026, 11 positions |
| Players like you | `LICHESS_TOKEN` | **not yet against the real service**, only with made-up answers in the documented shape |

To turn on the second one, make a token at https://lichess.org/account/oauth/token with every
permission off, put it in `backend/.env` and restart the backend. Then choose "Players like you" on
any position: numbers mean it works, and otherwise the page says that Lichess refused it.

## What Lichess says
From the API reference (github.com/lichess-org/api, `doc/specs/tags/openingexplorer/`):
- "The hostname for these endpoints is `explorer.lichess.org` and not `lichess.org`." The older
  `explorer.lichess.ovh` still answers but isn't documented.
- `/masters` takes `fen`, `play`, `since`, `until`, `moves` (12), `topGames`. `/lichess` also takes
  `variant`, `speeds`, `ratings` (0, 1000, 1200, 1400, 1600, 1800, 2000, 2200, 2500, each up to the
  next one) and `recentGames`.
- An answer has `white`, `draws`, `black` and `moves`, each with `uci`, `san`, `white`, `draws`,
  `black`. The numbers are games.
- "Only make one request at a time." After a 429, "waiting one minute before retrying will be
  sufficient" in most cases. Requests must have a `User-Agent`.
- Both are marked `OAuth2: []`: a token, but no permission. The reference is behind for masters.
  Lichess's own code has "reopen masters opening explorer to anon players" (lila `c2e3233`, 19 Nov
  2026), and its app followed (mobile pull request 4174). Without a token `/masters` answers and
  `/lichess` returns 401. If they close masters again, the page asks for the token there too.

## Decisions
- **Off until I click "See what masters play here".** Until then the pages have that one line more
  and Lichess is asked nothing. The choice is remembered in the browser. Lichess gets positions and,
  for players like me, a game type and rating range. Never a username.
- **A switch, not more columns**, for my moves and the openings page: that table is full. Results
  are from my side, and only shown for moves with 20 or more games.
- **A column** in the repertoire's replies. Replies I never met go below mine, so rows don't move
  when the answer comes in.
- **Common replies I'm not ready for** (start of My repertoire): shares multiplied along the line,
  with my own moves as certain. Shown from 1 in 200 games. Left out: positions with under 100 games,
  and replies I met twice or more, since "Replies you have no answer for" has those. How often I met
  one is counted over all my games, whatever the filters are.
- **Players like me**: my most played game type, or the one in the filter, and the middle of my last
  200 ratings in it. Lichess ratings cover 100 points each way. Chess.com ones cover 0 to 200 points
  up, because the same player's number is usually higher on Lichess. That is a rule of thumb. For me
  it gives blitz, 2000 to 2499.
- **Kept in a table for 30 days**, for all users, since it isn't about anybody here. In memory it
  would be gone with every restart, and the list needs up to 42 positions. An old answer is used
  when a new one can't be had.
- The page waits half a second on a position before asking, and the server sends one request at a
  time with half a second between them. After a 429 it asks nothing for a minute.

## Left out
- A dataset of our own. Lichess's monthly files are tens of GB, and a small extract would be
  thinnest exactly where I need it, a few moves deep.
- Example games, dates, other rating choices and the "player" database.
- Opponent prep. It shares the layout but doesn't use this.
