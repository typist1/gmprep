# gmPrep

A chess improvement app. It pulls a user's own games from Chess.com and Lichess, analyzes them with Stockfish, lets them review each game, and turns their mistakes into puzzles. The goal is to show players where they keep going wrong and drill those exact positions.

Starting with one user (me), but others may join later, so keep everything tied to `user_id`.

## v1 features
1. **Import:** by username, date range, number of games or all of them, and time class (bullet/blitz/rapid). Also paste a PGN.
2. **Batch analysis:** runs in the background with a progress bar. Never analyzes the same game twice.
3. **Game review (like Lichess):** step through moves with an eval bar, eval graph, labels, best moves and clocks. Each of my mistakes shows the punishing line and the top 2 moves with their lines, hidden until I click. Users can try their own moves with live Stockfish.
4. **Puzzles:** show the position before my mistake plus the opponent's last move, and I find a better move.

**After v1:** obvious vs. subtle mistakes, insights (the weakness dashboard) and the opening explorer.

**Don't build yet:** login page, hosting.

## Stack
- `frontend/`: React. Talks only to FastAPI, never directly to Supabase.
- `backend/`: FastAPI, plus a separate worker process that runs Stockfish through python-chess.
- `supabase/`: Postgres. The migration in `supabase/migrations/` is the source of truth for tables.
- `backend/app/main.py` only puts the app together. Where backend files go (`tests/test_structure.py` checks it):
  - `app/routes/`: every address, one file per feature with a `router` that's listed in `ROUTERS`. A route checks what the page sent, opens the connection, calls the feature and sends the answer. No SQL and no rules of the feature. Types for what pages send are in `inputs.py`.
  - `app/features/`: the rules and the SQL of each feature, with the same name as its route. Never FastAPI, Pydantic or `current_user_id()`: it takes `conn` and `user_id`.
  - `app/analysis/`: judging moves with Stockfish. `app/sites/`: getting games from Chess.com and Lichess.
  - `app/`: only what everything uses. `errors.py` has the errors a user should read: raise `NotFound`, `Invalid`, `Conflict` or `Unavailable`, never `HTTPException`. `shared.py` has the live engine, `Day` and `Step`.
- `frontend/src/pages.tsx` lists the pages and the menu.
- Where frontend files go (ESLint checks the imports). Paths like `clock/story.ts` below are inside `src/features/`:
  - `src/features/`: one folder per feature, named like its backend module, with its page, its requests in `api.ts` and its own css. Sentences go in `words.ts`.
  - `src/components/`: what you can see and 3 or more features use, like `Board`. `board.css` has the look of every page with a board.
  - `src/lib/`: shared logic you can't see, like `tree.ts`. Neither of these two may import a feature.
  - `src/api.ts`: only `request` and what most features need. `src/App.css`: only what the whole app shares.
  - Imports go in this order: packages, `api`, `components`, `lib`, other features, own files, css.
- `docs/features/` has the plan for training and prep, and the decisions behind each feature.
- Everything runs locally except the database. Stockfish path, database URL and my `user_id` go in `.env`.

## Running it
- **Everything**: `./start.py` starts the server, the worker and the frontend. Ctrl-C stops all three. Or one at a time:
- **Backend** (in `backend/`): `.venv/bin/uvicorn app.main:app --reload --reload-dir app`. Without `--reload-dir` it keeps rescanning `.venv` and wastes 40% of a CPU core. New setup: copy `.env.example` to `.env` and `pip install -r requirements.txt`.
- **Worker** (in `backend/`): `.venv/bin/python -m app.worker`. Needs Stockfish (`brew install stockfish`). Ctrl-C is safe: it continues where it stopped. It analyzes 2 games at once (`WORKERS` in `.env` changes it).
- **Frontend** (in `frontend/`): `npm run dev`. It proxies `/api` to port 8000.
- **Tests**: `npm test` in `frontend/`, and `.venv/bin/python -m pytest` in `backend/`. Database tests use a throwaway local Postgres, never Supabase.
- **Try it safely**: `backend/.venv/bin/python tools/demo.py` runs the whole app on a throwaway database. Add `-- node script.mjs` to check it in headless Chrome with `tools/browser.mjs`.

## Import rules
- Chess.com's API returns whole months and rate-limits parallel requests. Fetch one month at a time and filter by date and type ourselves. Lichess can filter for us.
- Store usernames in lowercase and compare them that way. Strip extras like `/black` from game URLs.
- Imports save in groups (`save_games`), because one trip to the database per game would take an hour for 10,000 games. What arrived is saved before a wait, an error or a closed page, and importing again goes on from there.
- Skip variants, games from a custom position, unfinished games and games with no moves.
- Map Lichess `ultraBullet` to `bullet` and `correspondence` to `daily`.
- Pasted PGN: use its game link as `url` if it has one. Ask the user which color they played.
- `user_games` links a user to a game and says which color they played. Two users can share one game.
- Save the game, its `user_games` row and all its moves in one transaction. If the `url` already exists, the game is already saved, so only add the `user_games` row.
- The same game can come under another link or without one, like a pasted one that is imported by username later. `saving.SAME` finds it by players, moves, result and day. Two games that both have a sure link are never the same.
- The site's copy fills in what a pasted game lacks, like clocks. Analysis, puzzles and notes stay.
- Pass 2 only covers sides played by our users. If the opponent joins later and imports a game whose status is `second` (pass 2 done), set it back to `first` so pass 2 runs on their side too.
- `user_games.imported_at` is the same for every game of one import. The game list shows the newest import first, then the newest games.
- `time_spent = previous clock - current clock + increment`, using that player's own last clock (`base_time` on their first move). Never below 0. Null if there are no clocks.

## Automatic imports
- `app/features/importing/syncing.py` decides when to look for new games, never the page. Details: `docs/features/sync.md`.
- Start from `accounts.sync_from`, never `last_synced`: a hand import with narrow filters sets that too. Only a complete check may move `sync_from` forward.
- Hold `import_lock(user_id)` around every `run_import`. Return its events through `stream()`, which frees the lock when the page is closed.
- `tools/demo.py` turns this off and blocks other sites, so a real username is never sent from a check. Keep it that way.

## Analysis (worker)
- **Pass 1, every move:** evaluate each position once, then fill in evals, win %, label and phase. Set status to `first`.
- **Pass 2, only the user's moves that lost 5+ points, deeper:** the top 2 moves from the position before (MultiPV 2) with their lines, the punishing line from the position after, and the eval at each depth. Update that move's evals and label, and add a `mistakes` row if it's still bad. Set status to `second`.
- Pass 1 uses depth 14 (`FIRST_DEPTH` in `.env` changes it). On this Mac depth 16 took 3.5 times longer and agreed with Lichess's labels no better.
- Pass 2 uses depth 18 (`SECOND_DEPTH`). Rerun it deeper by raising that and setting a game's status back to `first`.
- If pass 2 finds the played move was the best one, it counts as `good` with 0 lost.
- A game gets both passes before the next one starts: opened games first (that raises their `priority`), then the newest. So thousands of old games never keep a new one from its puzzles.
- Claim a game by setting `claimed_at` (use `FOR UPDATE SKIP LOCKED`). Refresh it while working and clear it after each pass. A claim older than 10 minutes is free again.
- On an error, set `failed` and save the message in `error`. One bad game must not stop the batch.
- Save evals in groups. On restart, continue from the first move with no eval.

**Formulas**
- Win % for White: `50 + 50 * (2 / (1 + exp(-0.00368208 * cp)) - 1)`. Forced mate is 100 or 0.
- `win_lost = max(0, win_before - win_after)`, both from the mover's side.
- Labels: inaccuracy 5+, mistake 10+, blunder 15+, otherwise good.
- Obvious or subtle (`clarity.py`): worked out when read, never stored. The gap is best move minus played move in win %, averaged over some depths of `eval_by_depth`, and counts as seen at half of `win_lost`.
  - Obvious: seen at depths 1-6, and it costs 2+ points of material against the best line, or misses or allows mate in 2.
  - Subtle: not seen at depths 1-6 or 6-10, and none of that damage.
  - Everything else is neither, and stays unmarked. Quiet losses that only Stockfish sees early belong here.
- Accuracy: Lichess's formula (lichess.org/page/accuracy).
- Phase: port Lichess's `Divider.scala` (scalachess). It uses the pieces on the board, not move numbers.

## Puzzle rules
- `is_puzzle` = mistake or blunder, `win_before` over 10 and `win_after` under 90.
- A user's puzzles are the ones where `moves.color` matches their `user_games.color`.
- Correct = within 5 win % points of the best move, not only the top move. If the move isn't in `top_moves`, check it with Stockfish at pass 2 depth.
- Hide the label, eval and original move until they answer. Point it out if they repeat their original mistake.
- A miss sets the interval to 1 day and the streak to 0. Correct answers go to 3, 7, then 21 days.
- No `puzzle_progress` row means it's a new puzzle.
- Puzzles are endless: a random due one first, then a random new one.
- I can keep trying after a miss, but only the first try while a puzzle is new or due changes the schedule. "Show answer" and "Hint" (which piece to move) count as a miss. `puzzles.record()` decides this, never the page.
- Every move tried goes in `attempts`. "Show answer" and "Hint" have no move, so they only update `puzzle_progress`.
- `next_due` is in the user's own calendar days. The page sends its date as `today`.
- Before an answer, only send the fields in `puzzles.QUESTION`. Obvious or subtle is part of the answer, in reviews too.
- Once answered, I can play on from the puzzle with live Stockfish. That is never saved.
- `PuzzleFilter` in `puzzles/picking.py` picks which puzzles to serve, and `puzzles/filter.ts` mirrors it in the address. Named sets go in `PRACTICE` (SQL) or `PRACTICE_IDS` (Python). A name that hints at the answer shows as "from Insights" until answered.
- The review and puzzles share `judging.py`.

## Puzzles that go on
- After a right move, `puzzles/lines.py` asks Stockfish if the next one is a real decision with one answer, up to 3 moves. Reasons: `docs/features/lines.md`.
- The schedule only moves at the first miss or once the whole line is found. A right first move and a wrong second one is a miss.
- Until then only the opponent's reply is sent. Never say beforehand that a puzzle goes on.
- `attempts.line` is what was played before the try. For tries at the puzzle's own position use `line = '{}'`, and never read `correct` there as "solved".
- Tests that post a right puzzle move need the `one_move` or a `stockfish` fixture, or real Stockfish decides if it goes on.

## Insights rules
`insights.py` counts on read and writes the headlines, so what the page claims is tested in Python.
- **Bad move** = mistake or blunder. Only fully checked games (`second`) count, so all labels have the same depth. Rates leave out positions with `win_before` outside 10-90, and each section says which phases it covers.
- A headline may only claim a difference that passes `compare`: 100 moves, 20 games and 10 bad moves on both sides, and a 95% range that stays on one side of "no difference". The range is worked out per game, not per move. Otherwise it says there is no clear difference, or not enough games.
- Say where it goes wrong, never why.
- Only one section leads: the clear weakness with the most bad moves beyond its comparison. Sections overlap, so never add them up.
- Never mix time classes in anything about clocks. `CLOCK_STEPS` and `THINK_STEPS` must agree with `PRACTICE`.
- "Defending" shows no rates: with 20% left there is little to lose, so bad moves look rare there whatever I play. Reasons, and why there is no playing it out: `docs/features/defending.md`.
- Never compare the user's bad moves with their opponents', whose moves only get pass 1. Comparing clocks is fine.

## Progress
- `#/progress` (`progress.py`) answers "is it getting better?". Why each measure is in or out: `docs/features/progress.md`.
- Games are compared in full groups of 100, oldest first. Never compare a group that isn't full: testing after every game finds changes that aren't there.
- A claim has to pass `change`: 99%, worked out per game. Never say practice caused it.
- One time control on one account at a time, rated games only, never pasted ones.
- Bad moves and winning games only use groups that are fully analyzed with the same depths and Stockfish version.
- Never show a success rate for puzzles. Missed ones come back sooner, so it falls while I learn.
- Never add "left my repertoire" as a trend: it changes when lines are saved, not only when I play better.

## Tactic tags
- `motifs.py` names what a mistake missed (in `top_moves[0].line`) and what it allowed (in `punishing_line`). Never mix the two up. Like `clarity.py` it's worked out when read and never stored. Reasons and how each kind was checked: `docs/features/motifs.md`.
- A wrong tag is worse than none. A tactic counts only if its line wins 2+ points of material or mates, and the other line doesn't. Most mistakes stay untagged, and the page never says why.
- Before changing or adding a kind, look at the real positions it tags, on the board.
- Tags give the answer away: show them only with the answer. The practice sets show as "from Insights" until then.
- Insights shows plain counts. Never call a kind a weakness because it's the most common, and never compare missed with allowed.
- How often I found one is only counted for free pieces and mates in 3, since good moves have no saved line.
- The definitions are our own. Lichess's tagger is AGPL, so don't copy code from it.

## Notes
- One note per user, game and ply (0 = the whole game), with text and at most one kept line. Reasons: `docs/features/notes.md`.
- They point to `user_games`, never to `mistakes`, which analyzing again can change.
- A note can give the answer away. Never send one with a puzzle's question, or say there is one. In a review, a note on an unsolved mistake stays hidden unless it was written during this visit.
- `notes.line` starts from the position **before** the note's move, which is also the puzzle's position.
- Notes save by themselves through `notes/notebook.ts`. Don't let anyone write before the notes have loaded: that would replace one they can't see.
- Plain text only. Never render it as HTML.
- A page with keyboard shortcuts has to ignore keys typed in a `textarea`.

## Training
- `#/train` has today's session and the practice modes. To add either, read "Adding to Train" in `docs/features/README.md`. Practice pages don't get their own menu entry.
- The session stores nothing. A puzzle was done today if `next_due - interval_days` is today, so always set those two together. Don't count `attempts` for this: Hint and Show answer save none.
- `training.py` picks the session's puzzles in a fixed order. `#/puzzles` stays random and endless.
- Timestamps become the user's days with the `zone` the page sends, next to `today` (`shared.Day`).
- `?session=1` at the end of an address means it was opened from the session. Keep it when changing the address.

## Play it out
- `#/playout`: a winning position from a game I didn't win, against full-strength Stockfish. Rules and reasons: `docs/features/playout.md`.
- An exercise is a game, not a ply. The ply comes from the evals until it's tried, then `playout_progress.ply` keeps it.
- The server decides when it's over and saves it in that same request (`ended_by_rule`, `ended_by_eval`). The page only shows it.
- Use `is_repetition(3)` and `is_fifty_moves()`. python-chess's `can_claim` versions also say yes when only the next move would reach it.
- `wins` and `turns` start with the starting position, then have one per move of mine.
- No eval while playing. A retry from the middle is `practice` and is never saved.
- Its session step takes turns with the clock round and the lost game (`training.fit`).

## Frontend style
- Read `gmPrep-design/STYLES.md` before any frontend work. `gmPrep-design/design/` has a picture and the HTML of each page.
- Importing stays a popup, not the page in `import.png`. It closes when an import by username starts, and the progress and result show on the Games page.
- In a review, going to one of my mistakes opens it like a puzzle: the position before it, where I play a better move and can retry. The answer stays hidden until I find it or ask. Stepping with the arrow keys just shows the game.
- A try is judged like a puzzle answer. Stockfish stops early if the move is 25+ win % points behind at depth 12.
- Those tries aren't saved. Only the puzzle page uses `attempts`.
- Every eval bar is 28px wide with the number written at White's end.
- The eval graph has dots for all my inaccuracies, mistakes and blunders, and lines where the middlegame and endgame start.
- Other moves show a green arrow when Stockfish preferred something else.
- Describe moves in plain words ("a big blunder", "You went from winning to about even"), never with win percentages. The wording is in `lib/words.ts`.
- Its tokens are in `src/index.css` and used from plain CSS. Tailwind and shadcn aren't installed.

## Game list
- The address holds the filters (`games/filters.ts`): `#/?search=caro&result=lost-on-time`. `App.tsx` keeps the last one while another page is open, so Back and the menu both return to it. Reasons: `docs/features/search.md`.
- The search only looks at what a row shows: the opponent and the opening. Every word has to match, in any order. `games.PLAIN` evens out hyphens, apostrophes and accents, because Chess.com and Lichess write names differently.
- `MATCHES` in `games.py` is used for both the rows and the count. Put new filters there.

## Review page
- A game counts as reviewed (`user_games.reviewed_at`) once I reach its last move or have seen the answer to all my mistakes. The check button by the board changes it by hand.
- Live Stockfish runs in the backend (`app/analysis/live.py`), one position at a time. A newer request stops the older one.
- `cp`, `mate` and `win` from `/api/evaluate` are all from White's side.
- Tried moves live in a tree in the browser (`lib/tree.ts`). They're only saved when I press "Keep this line", as part of a note.
- While a game isn't fully analyzed, a line above the graph says what the worker is doing with it (`AnalysisStatus.tsx`). Only say "analyzing" when `analyzing` is true: opening a game puts it first in line, but the worker finishes its current game first.

## Openings page
- `openings.py` groups games by position (the first four FEN fields), not by move order, and covers the first 15 moves (`MAX_PLY` = 30). The page loads everything for one color and filter at once, so stepping never waits.
- Only positions that 2 or more games reached are sent. Past those, live Stockfish starts by itself.
- Names come from `opening_names.tsv`, a public list, not from `opening_name`, because each site names openings its own way. An opening's row counts every game that went through its position, so it matches the explorer and its puzzles.
- Mistakes are counted out of the analyzed games only. A move judged in one game counts the same in games that aren't analyzed yet.
- A move that Stockfish liked best costs nothing, even if its eval dropped. That is noise. Costs are shown in pawns.
- A repeated mistake is a bad move played from the same position in 2 or more games. Inaccuracies count, even though they aren't puzzles.
- The better move stays hidden until I ask, since these positions are also puzzles.
- Its practice button uses the `position` and `max_ply` puzzle filters. Both pages count only puzzles that are due or new today, so the number is what opens.

## Clock training
- `#/clock` ("Decide now"): positions I once thought long about, with a twelfth of the starting time to choose. Reasons: `docs/features/clock.md`.
- Never pick its positions by how the move turned out, and never leave the good ones out. The page compares my choices with the games, and that would make it unfair.
- Its tries go in `clock_tries`, never in `attempts` or `puzzle_progress`.
- The game's own move keeps its saved result. Others are checked as deep as that position was: pass 2 depth if it has `top_moves`, otherwise pass 1.
- `clock/story.ts` writes the clock notes in the review. They say how a long think turned out, never that it was needless: pass 1 has no second-best move to show that.
- Never mix time classes in anything about clocks, and never count daily games.
- The session has room for one of `training.TAKE_TURNS` a day.

## Repertoire
- `repertoire` holds one move per user and position, and nothing else. Lines, the opponent's replies and what is trained are always worked out by following the moves from the start (`Lines`). Never store a line.
- Moves no line reaches are "set aside": never deleted by themselves, and never counted, shown as mine to train or compared with games.
- Practice history is keyed by `(position, move)`, never by line or order. Get the positions from `repertoire.cards()`.
- Nothing is saved without a click, and an import never replaces a move I already chose.
- The review says where a game left the lines, but never which move was saved there, because that can be the answer to one of the game's mistakes.
- On the board a blue arrow is my saved move and a green one is Stockfish's.
- `openings/useWalk.ts` and `WalkLayout.tsx` are the board, address and keys of both the openings and the repertoire page.

## Opening drills
- `drill_tries` only has the first try of each day, never edited. When a move comes back is worked out by `drills.remember()` from those and my games, and never stored.
- A right move counts only once it's due, a wrong one always. Games count like drills, except daily ones and ones without a date.
- "New" means never played right in a game or drill. Those are shown before they're asked, 5 a day at most.
- A game that didn't follow the saved move isn't called a mistake. Say what I played.

## Opponent prep
- An opponent's games stay as JSON in `opponents`, never in `games`, so they never count as mine. Everything in it is from the opponent's side.
- Getting games runs in a server thread (`fetching.py`) and goes on without the page. The worker then checks their openings (`check.py`), before my own games. Only its first process does that, since nothing claims an opponent.
- What the check finds is kept in the games as `bad`, once per position and move, and counts in every game that has it. A game without `checked` still has to be done. Saving must fail if `fetched_at` changed.
- "Where they go wrong" needs a move played 2+ times that still loses 5+ points at pass 2 depth. Say how often they played it, never that it's a weakness of theirs. Say it fits my moves only if I have a move for every position on the way.
- `players.py` looks up a name while I type. It never waits for a rate limit, and a similar name must never look like the exact one.
- Never call an opening their weakness from its score alone. `stands_out` compares it with the ratings and needs 20 games.
- "What to get ready" follows `saved`, then `usual_move`. The filters are for their games, never for mine.
- Read only the first 15 moves. `chesscom.raw_games` and `lichess.raw_games` are the shared way to ask the sites, always one request at a time.

## Moves other players choose
- `explorer.py` asks Lichess's opening explorer. Masters need no token, "Players like you" needs `LICHESS_TOKEN`. What Lichess says and what isn't tested yet: `docs/features/explorer.md`.
- Off until I turn it on. Never ask Lichess while it's off, or before I stay on a position for a moment.
- Every request goes through `explorer.lichess`, one at a time. Never send a username or show the token.
- `explorer_positions` is shared by all users, so nothing about a user may go in it.
- Its shares are how often others play a move, not how good it is. Never use them to label a move.

## Is it safe?
- `#/spot` (`spotting.py`): a move I played, and I say whether the opponent can punish it and how. Reasons and numbers: `docs/features/spotting.md`.
- Unsafe = `motifs.py` says it allowed a tactic. Bad moves without one are never asked, since they have no clear answer.
- A safe move isn't just a `good` one: the eval has to agree with the material (`is_safe`), or a piece can be lost anyway.
- Safe moves are picked to look like the unsafe ones (`looks`). After changing which moves are asked, measure again that no simple rule tells them apart.
- Never send how many are unsafe, or anything that hints at it, like the clock.
- Its tries go in `spot_tries`, never in `attempts` or `puzzle_progress`. The answer never shows the better move, because that's still a puzzle.

## Calculate
- `#/calculate` (`calculate/`): a hard position, and I write down my whole line before Stockfish shows anything. Reasons and numbers: `docs/features/calculate.md`.
- The worker finds the positions (`finding.py`) when no game waits. Never pick them by how the game went on, and never say or hint that it went wrong there.
- The board never moves before the answer.
- `grading.py` stops at the first move that breaks the line. Compare evals only with ones from the same kind of search.
- Its tries go in `calculations`, never in `attempts` or `puzzle_progress`.

## Endgames
- `endgames/` asks Lichess's tablebase, only through `look_up`, one request at a time. Only positions are sent. `tablebase_positions` is shared by all users.
- The tablebase alone decides if a move is right. Never let Stockfish or a label stand in for it: Stockfish only picks the other side's move among drawing ones.
- Never add a position to `theory.py` without its tablebase answer in `tests/endgame_facts.json`.
- `endgame_tries` only has the first try of each day, never edited. When an endgame comes back is worked out by `remember()`, never stored.
- Before an answer, the page never gets `Exercise.played` or `idea`.
- `playout/Moves.tsx` and `useSteps.ts` are the move list and arrow keys of both this and "Play it out".

## Data rules
- The database is far away: every query costs about 0.2 s and downloading is the slow part. Ask few questions, and only for the columns and rows that are used.
- `kept.py` keeps what was read from my games in memory and only downloads games that changed. It goes by the game's row, so anything that writes `moves` or `mistakes` must also update that row in `games`, in the same transaction. Never keep anything that changes when I practice, like which puzzles are due.
- Insights, Train and Progress show what they loaded last (`useLast.ts`), dimmed, until the new answer is there.
- `db.connect()` hands out connections that were used before, because opening one takes over half a second. Always use it in a `with`, and never change session settings on one.
- `cp` and `mate` are from White's side. Only one is ever set.
- A move is unanalyzed only when `cp_after` AND `mate_after` are both null. Checkmate is `mate_after = 0`, and stalemate is `cp_after = 0`.
- Moves are stored as UCI everywhere, including inside JSON. SAN is for display only.
- `top_moves`: up to 2 of `{"move", "cp", "mate", "win", "line"}`, with `win` from the mover's side.
- `eval_by_depth`: `{"before": {"1": {"cp", "mate", "win"}, ...}, "after": {...}}`, for the positions before and after the move, with `win` from the mover's side.
- Lines are up to 6 plies (3 moves per side), shorter if the game ends. Each `line` starts with that top move. `punishing_line` starts with the opponent's reply to my mistake.
- Clocks, ratings, names, openings and dates can be missing. The UI should say so, not break.
- Rerunning pass 2 must update `mistakes` rows, never delete them. Deleting one also deletes its puzzle history.

## Working rules
- Pushing to `main` runs migrations on the live database. Never push without asking me.
- Change tables only with a new migration, never in the dashboard and never by editing one that's already deployed.
- RLS is on with no policies, and the backend bypasses it. Every query for user data must filter by `user_id`.
- Never commit `.env` or put database credentials in the frontend.
- Build in this order: import + pass 1 on 20 games (compare labels with Lichess), pass 2, review page, puzzles.