# Clock training

Two parts: a review says where the time went in that game, and **Decide now** (`#/clock`, opened
from Train) replays positions I once thought long about, with only a few seconds to choose.

## Is it worth it?
Yes, but not for the reason it seems. From the 278 analyzed 3+2 games:

- **The clock is lost between moves 6 and 20.** A typical game has 3 thinks of 20 seconds or more.
  They take 40% of all my time. After that I'm under 30 seconds from about move 20, and half of my
  bad moves (382 of 742) are played there.
- **Long thinks are a mixed bag.** Of 822, 48% lost next to nothing, 35% lost a little and 17% were bad
  moves. Longer didn't look better: Stockfish's move came up 28% of the time from 20 seconds and 28%
  from 40. Hard positions take longer, so this doesn't prove the time was wasted.
- **Losing on time is mostly the end of the story.** In 41 of 62 I was already losing when it ran out, in
  17 I was about even or better. But when I first went under 30 seconds, 27 of them were still fine.

So what can be trained is choosing sooner while there's still time, not moving faster at the end.

## In the review
A few sentences at the start of a game, with links to the moves:
- The 3 longest thinks (a ninth of the starting time or more: 20 s in 3+2) and how each one turned out.
- When the clock got low, what the opponent had then, and how many of the bad moves came after it.
- The worst bad move played almost at once (a sixtieth of the starting time: 3 s) with time left. In 1 of
  9 games.
- For a game that ended on time, how the position stood.

**What separates time well spent from wasted time?** The data only shows how a think turned out, and
whether the game was already decided (9% of the long thinks). It can't show that a decision was easy:
pass 1 stores one best move and no second one. So the review says how it turned out and stops there.

"Low" is the same as in Insights and the "low on time" puzzles (a minute in blitz). Daily games get
nothing, and a game without clocks says so. It's all worked out in the browser (`clock/story.ts`).

## Decide now
Ten positions where I thought for a ninth of the starting time or more. The clock
gives a twelfth of the starting time, 15 seconds in 3+2. Only the first position of a round waits: I see
it **before** the opponent's move, and when I'm ready the move is played and the clock starts. After that
the clock runs as soon as I see a position. Then it shows my move next to the one from the game.

- **Why this mode:** it's the exact decision that costs me the time, and the result answers the real
  question: was my quick choice as good as the long think? Puzzles against a clock would teach the wrong
  thing: a puzzle always has something to find, and most of these positions don't.
- **Good and bad thinks both come up**, in the mix they had (71% were good moves). They're picked at random
  and never by how they turned out, or comparing with the game wouldn't be fair.
- **Why 15 seconds:** to have a minute left at move 20 of a 3+2 game, moves 6 to 20 can take about 10
  seconds each. The normal ones take less, so a hard one can have 15.
- **Why only the first one waits:** a round shouldn't start before I'm looking. Waiting at every position
  let me think without a clock, since almost the whole position was already there.
- **When the time runs out** there's no late answer. It counts as not finding a good move.
- **What is good:** within 5 win % points of the best move, like a puzzle. The game's own move uses its
  saved result, so playing it again gives the same answer.
- **Only one kind of game at a time:** the one with the most positions left.
- Each position comes once. There are about 2 or 3 new ones a game.

I've had these positions before, which helps the second time. The page says that next to the totals.

## It doesn't touch the puzzle schedule
Most of these positions aren't puzzles. For the 45 that are, a miss against the clock would send a puzzle I
know back to one day, and a good move here says nothing about the days in between. The tries go in their
own table, `clock_tries`, which also keeps a position from coming twice. Seeing an answer here can spoil
its puzzle a little, just like a review does.

## In today's session
Every third day, **instead of** the lost game. Ten positions should take around 5 minutes (a guess: nobody
has done a real round yet). With playing a position
out the three take turns, so the session doesn't grow.

## In Insights
One sentence under "Time trouble": how many games were lost on time, and in how many I was already
losing. The rest was there already.

## Left out
- **A pace trainer** ("be at move 20 with a minute left"). It needs a whole game, and a real one does it
  better.
- **Practicing with 5 seconds.** Under 10 seconds it's about the mouse.
- **Choosing the seconds or the kind of game.**
- **Saying a think was unnecessary**, and warnings about the clock during a game.
