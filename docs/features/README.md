# Training and prep: the plan

gmPrep already finds where I go wrong (reviews, insights, openings). These features train it.
What my first 300 games showed: half my losses are on time, about 1 in 5 clearly winning
games isn't won, and I had tried 8 of about 300 puzzles.

Each feature has one page here: what it does, why it's worth it, the decisions and what was left
out. A feature that isn't worth building gets a page saying why instead.

## Where things go
- **Backend:** one module per feature in `app/features/`, with its rules and its SQL. Past about
  500 lines, or with parts that stand alone, make it a folder. Its addresses go in
  `app/routes/<feature>.py` with their own `router`, which is added to `ROUTERS` in `main.py`.
  Request types and the date check are in `routes/inputs.py`, the live engine is in `shared.py`.
  `tests/test_structure.py` fails when SQL is in a route or web code is in a feature.
- **Frontend:** one folder per feature in `src/features/` with its page, `api.ts` and css. Add the page to `PAGES` in
  `pages.tsx`. Its requests go in its own `api.ts`, not the shared one.
- **Menu:** Games, Train, Openings, Insights, Opponents. Everything I practice is reached from
  Train. New practice modes add a row there, not a menu entry.
- **Tests:** `tests/test_<feature>.py`, and `*.test.ts` next to the logic, or in `src/lib/tests/` for `lib`.
- **Migrations:** one per feature that needs it, with the number below. RLS on, no policies.
- Reuse `Board`, `EvalBar`, `Line`, `LiveLines`, `useLiveEval` and `tree.ts` before writing new ones. They are in `src/components/` and `src/lib/`.

## Adding to Train
Two lists, no framework. `docs/features/session.md` has the reasons.

**A practice mode** is one entry in `MODES` in `src/features/training/steps.ts`: its name, one line about it and
its address.

**A step in today's session** is two entries:
1. Backend: a function in your module, added to `STEPS` in `training.py`. The order there is the
   order on the page.
   ```python
   def step(conn: Connection, user_id: UUID, day: Day) -> Step:
       return Step("drills", done=2, total=5, about={"line": "Caro-Kann"})
   ```
   `day.today` is the user's date. For timestamps use `(at at time zone %(zone)s)::date`.
   `total=0` hides the step. Work out `done` from what you already save. `Day` and `Step` are in
   `shared.py`, so your module never imports `training`.
2. Frontend: its type in the `Step` union in `src/features/training/api.ts`, and its words and address in
   `STEPS` in `src/features/training/steps.ts`. TypeScript complains until both are there.

If it saves tries with a timestamp, add them to `PRACTICED` in `training.py` so they count for the
streak.

A page opened from the session has `IN_SESSION` (`?session=1`) at the end of its address and keeps
it when the address changes. Check it with `inSession(location.hash)` and show `SessionBar`, which
says where you are and links back to `#/train`. Go there when your step is done.

The whole session should stay around 15 minutes. A new step has to be short, only show up on some
days, or take time from another step.

**Counting it as practice:** add the table to `PRACTICED` in `training.py` for the days, and to
`AMOUNTS` in `progress.py` for how much was done each week.

## Order
| # | Feature | Module | Page | Migration |
|---|---|---|---|---|
| 1 | Daily session | `training.py` | `#/train` | none |
| 2 | Import new games by itself | `importing/syncing.py` | Games | `20261225020000` |
| 3 | Play it out | `playout.py` | `#/playout` | `20261225030000` |
| 4 | Clock training | `clock.py` | `#/clock`, review | `20261225040000` |
| 5 | My repertoire | `repertoire/` | `#/repertoire` | `20261225050000` |
| 6 | Opening drills | `drills.py` | `#/drills` | `20261225060000` |
| 7 | Opponent prep | `opponents/` | `#/opponents` | `20261225070000` |
| 8 | Moves other players choose | `explorer.py` | Openings | `20261225080000` |
| 9 | Full-line puzzles | `puzzles/lines.py` | puzzles | `20261225090000` |
| 10 | Tactic tags | `motifs.py` | puzzles, review, insights | none |
| 11 | Progress over time | `progress.py` | `#/progress`, under Insights | none |
| 12 | Endgame trainer | `endgames/` | `#/endgames` | `20261225120000` |
| 13 | Is it safe? | `spotting.py` | `#/spot` | `20261225130000` |
| 14 | Notes and saved lines | `notes.py` | review, puzzles, `#/notes` | `20261225140000` |
| 15 | Finding a game | `games.py` | Games | none |
| 16 | Defending | `insights.py`, `puzzles/` | Insights, puzzles | none |
| 17 | Calculate | `calculate/` | `#/calculate` | `20261230010000` |

Not built, and why:
- **A plain-English "why" for each mistake:** tactic tags cover the clear cases. The rest would need a language model, which can be confidently wrong.
- **Extra puzzles from a public set:** there are hundreds of my own that I haven't tried.
- **A human-like opponent (Maia):** needs a second engine and its networks. Full-strength Stockfish is the harder test for winning won games.
- **Comparing me with players at my rating:** needs a large collection of other people's analyzed games.

A migration is only made if the feature has to store something new.

## Rules every feature follows
- Everything in `CLAUDE.md` still holds. Queries filter by `user_id`.
- Never claim something the data can't show. Say when there isn't enough.
- One Stockfish serves the whole app and runs on a 2-core laptop next to the worker. Keep
  searches short, and never start a second engine in the server.
- No new packages unless the feature is impossible without one.
- Work without the network, a token or the worker: say what's missing instead of breaking.
