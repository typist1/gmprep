# Progress over time

`#/progress`, the second page under Insights: my rating, three things training is aimed at, and how
much I practiced. It answers "is it getting better?", or says it's too early.

## Is it worth it?
Yes, but only with full groups of games and few claims. In my 294 blitz games, ratings and
results go back five weeks, so those can be compared today. Bad moves have to wait until the older
games are fully analyzed.

A line that moves every week would look useful and mean nothing. This is how big a change has to be
before it's clear of luck (99%), worked out from how much my own games differ. Most of them only
had pass 1 then, so the sizes are close, not exact:

| | Now | 50 against 50 games | 100 against 100 | 200 against 200 |
|---|---|---|---|---|
| Bad moves, in 100 moves | 9 | 3.0 | 2.1 | 1.5 |
| Lost on time, in 100 games | 22 | 21 | 15 | 11 |
| Winning games won, in 100 | 74 | 29 | 20 | 14 |
| Bad moves under a minute, in 100 | 16 | 9 | 6 | 4 |

## The decisions
- **Groups of 100 games, not weeks.** I play 2 games on some days and 31 on others. At 50 games only
  a third fewer bad moves would show. At 100 it's a quarter, and I play that many in one to two weeks.
- **Only full groups count.** They start at the oldest game, so the points stay where they are and
  nothing is tested again after every game. Importing older games does move them.
- **The first third against the newest third**, so 1 group against 1 until there are 6. It shows
  smaller changes as history grows. The page has the last 12 groups.
- **99%, not the 95% of Insights**, because three things are tested at once and again with every new
  group. With 200 games drawn at random from mine, so nothing changed, the page claimed something 3% of
  the time. With 30% fewer bad moves it noticed 83% of the time, and with half the losses on time 84%.
- **The range is per game**, like `insights.compare`, and never smaller than plain chance. Results
  don't come in streaks by day more than luck would (bad moves 0.8 times, lost on time 0.8, winning
  games 1.4 with 14% odds of that by luck), so games can be counted one by one. `compare` itself isn't used: it needs 10
  bad results on both sides, so going from 22 losses on time to 5 would be "not enough".
- **One time control on one account.** 3+2 and 5+0 are both blitz but have different clocks, and every
  account has its own rating.
- **Rated games only**, and no pasted ones, since those are picked by hand.
- **Same Stockfish settings only.** Groups checked with another depth or version than the newest
  are left out, and the page says so. Checking them again brings them back.
- **A group needs all its games analyzed.** The newest are analyzed first, so half a group
  wouldn't be a fair sample.
- **Rating is shown as it is**, with how many points a usual group covers (114 for mine). There's no
  test, because one rating depends on the one before.
- **Lost on time is out of all games**, not out of the losses. That share also changes when I lose more in
  other ways, and it needs a bigger change to be clear (28 points instead of 15).

## Practice
Days a week and how much of each kind. No success rate: missed puzzles come back sooner, so
it falls while I learn. "Still right after a week" can't be counted either, since Hint and Show
answer save no try, so misses would be missing. What can be said is how many puzzles were right three
times in a row, which takes at least 10 days.

## Left out
- **Bad moves low on time:** needs 38% fewer to show in 100 games, and lost on time covers it better.
- **Time left at move 20:** it runs in streaks by day (2.3 times more than luck), so 100 games
  say much less than they seem to.
- **Leaving my repertoire first:** it changes without any training. With lines saved from my newer
  games, I left first in 34 older games and 16 newer ones as Black, and 19 and 6 as White, before a
  single drill. The repertoire page already shows where I leave.
- **Share of games won:** the rating keeps it near half.
- **A mark where practice started:** it would suggest the practice is the reason.
- **Filters for color and period:** they'd cut the groups in half or move them.

No migration: everything is worked out when the page is opened.
