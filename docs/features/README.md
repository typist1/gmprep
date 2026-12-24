# Training and prep: the plan

gmPrep already finds where I go wrong (reviews, insights, openings). These features train it.
What my first 300 games showed: half my losses are on time, about 1 in 5 clearly winning
games isn't won, and I had tried 8 of about 300 puzzles.

Each feature has one page here: what it does, why it's worth it, the decisions and what was left
out. A feature that isn't worth building gets a page saying why instead.

## Where things go
- **Backend:** one module per feature in `app/`, with its rules, its SQL and its own `router`.
  Add the router to `ROUTERS` in `main.py`. Past about 500 lines, make it a folder. Shared
  request types, the date check and the live engine are in `shared.py`. Never import `main`.
- **Frontend:** one folder per feature with its page, `api.ts` and css. Add the page to `PAGES` in
  `pages.tsx`. Its requests go in its own `api.ts`, not the shared one.
- **Menu:** Games, Train, Openings, Insights, Opponents. Everything I practice is reached from
  Train. New practice modes add a row there, not a menu entry.
- **Tests:** `tests/test_<feature>.py`, and `*.test.ts` next to the logic.
- **Migrations:** one per feature that needs it, with the number below. RLS on, no policies.
- Reuse `Board`, `EvalBar`, `Line`, `LiveLines`, `useLiveEval` and `tree.ts` before writing new ones.

## Order
| # | Feature | Module | Page | Migration |
|---|---|---|---|---|
| 1 | Daily session | `training.py` | `#/train` | `20261225010000` |
| 2 | Import new games by itself | `syncing.py` | Games | `20261225020000` |
| 3 | Play it out | `playout.py` | `#/playout` | `20261225030000` |
| 4 | Clock training | `clock.py` | `#/clock`, review | `20261225040000` |
| 5 | My repertoire | `repertoire.py` | `#/repertoire` | `20261225050000` |
| 6 | Opening drills | `drills.py` | `#/drills` | `20261225060000` |
| 7 | Opponent prep | `opponents.py` | `#/opponents` | `20261225070000` |
| 8 | Moves other players choose | `explorer.py` | Openings | `20261225080000` |
| 9 | Full-line puzzles | `lines.py` | puzzles | `20261225090000` |
| 10 | Tactic tags | `motifs.py` | puzzles, insights | `20261225100000` |
| 11 | Progress over time | `trends.py` | Insights | `20261225110000` |
| 12 | Endgame trainer | `endgames.py` | `#/endgames` | `20261225120000` |
| 13 | Is there a tactic? | `spotting.py` | `#/spot` | `20261225130000` |
| 14 | Notes and saved lines | `notes.py` | review | `20261225140000` |

A migration is only made if the feature has to store something new.

## Rules every feature follows
- Everything in `CLAUDE.md` still holds. Queries filter by `user_id`.
- Never claim something the data can't show. Say when there isn't enough.
- One Stockfish serves the whole app and runs on a 2-core laptop next to the worker. Keep
  searches short, and never start a second engine in the server.
- No new packages unless the feature is impossible without one.
- Work without the network, a token or the worker: say what's missing instead of breaking.
