# Daily session and the Train page

One button that gives about 15 useful minutes and then says it's done. The Train page
(`#/train`) shows today's steps, and below them the ways to practice for longer.

## Is it worth it?
Yes. The data from 300 games:
- 310 puzzles, 6 of them tried, all in one sitting. I play about 20 games a day and those make
  about 60 new puzzles. Trying them all isn't possible, so picking the right few matters most.
- 129 lost games. Of the 2 games reviewed so far, both were wins.

## Today's steps
1. **8 puzzles:** due ones first, then new ones. The 6 tried so far took 75 seconds each with
   reading the answer, so 8 are about 10 minutes and leave 5 for the game. That's a small sample.
   Change `SIZE` in `training.py` if it turns out wrong. One or two of them ask for more than one
   move (`lines.md`), about a minute more.
2. **The newest lost game not reviewed yet.** Only games that are fully checked, since the others
   have no answers to show.

The lost game takes turns with a position to play out (`playout.md`), a round against the clock
(`clock.md`) and three endgames (`endgames.md`), since they take about the same time. `fit()` in `training.py` does that.

Between them, on days when something is due or new: **up to 10 opening moves**, about 2 minutes (`drills.md`).

## What counts as done today
Nothing new is stored.
- **Puzzles:** the ones whose schedule moved today. `record()` always sets `next_due` to that day
  plus `interval_days`, so `next_due - interval_days` is the last day a puzzle counted, in the
  user's own calendar. It includes Hint and Show answer, which save no attempt, and leaves out
  repeats that weren't due. It gave the right day for all 6 puzzles tried so far.
- **Where they were done doesn't matter.** Eight puzzles from Insights finish the step too.
- **Lost game:** `reviewed_at` is today. It's a moment, not a day, so the page sends its timezone.
- **Streak:** days with a tried move or a reviewed game, from the same kind of timestamps. A day
  with only hints and shown answers doesn't count, because `puzzle_progress` keeps just the last
  day of each puzzle and that would make the streak shrink later. Unmarking a review can shorten
  it. It's only shown from 2 days, and nothing is said when it ends.

A session that runs past midnight starts over, since the puzzles' days change then too.

## Order
- **Due:** shortest interval first, so the ones I missed come before the ones I know.
- **New:** the worst move of each game, newest game first. Then each game's second worst, and so on.
  On my games that gives 8 blunders from 8 different games, all from the last day. Going only by
  size would ignore how recent they are, and going only by date would take them all from the last
  2 or 3 games.
- **Repeated mistakes** can't be used: no position came up as a puzzle in two games.
- The order is fixed, so a reload can't be used to skip a puzzle. `#/puzzles` stays random.

## Risks
- **Repeats crowd out new puzzles.** In a simulation of a session every day, new ones drop to about
  2 a day in the first two weeks and to 1 or fewer after that. Keeping 3 places for new ones doesn't
  help: about 45 due puzzles are left waiting after a month and the pile keeps growing. The cause is
  that a known puzzle returns every 21 days without end. Fixing that means changing the puzzle
  schedule, not the session.
- **A growing session.** Every later feature wants a step. See the rule in `README.md`.

## Left out
- Choosing the size, reminders, goals and badges.
- A time estimate on the page. 6 puzzles are too few to promise one.
- Skipping blunders made with almost no time left (28% of puzzles). They're still worth seeing
  calmly, and clock training is its own feature.
