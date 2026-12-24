# Play it out

I take over my own position from a game I was clearly winning but didn't win, and play it to the end
against Stockfish. The page is `#/playout`, opened from Train.

## Is it worth it?
Yes. Insights shows that I fail to win about 1 in 5 clearly winning games, and nothing trained that:
a puzzle stops after one move. In the 284 analyzed games, 33 of the ones I didn't win had a clearly
winning position (85%+ on one of my turns). Not all of them make a good exercise:

- **12 were flickers.** The opponent blundered and I missed it right away. That's one hard move, so
  it's a puzzle already.
- **2 only had moments in the middle of a fight:** in check, or a piece about to be taken back.
- **19 are left**, about 1 in every 15 games. I play about 20 games a day, so there are always new
  ones. I had a median of 12 seconds left in them, so most were lost to the clock, not to the
  position. That's why playing them calmly is worth it.

A deeper look (1 second each, 6 lines) agreed all 19 are winning, and in 15 of them several
moves keep the win, so they're about technique, not about finding one move.

## Which position
One per game: **the last of my turns that was winning, calm, and where my own move kept the win.**
- `win_before` from 85 to 97, no forced mate yet. Above that there's nothing left to practice.
- The move I played kept it at 85 or more. So the win lasted, and there's a move a person finds.
- The opponent's move before it wasn't a check or a capture.

It's the last such turn, so what went wrong comes soon after. In games lost on time it's near the end,
and if I was still winning when the time ran out the page says so.

## The opponent
- **Full strength, half a second a move.** In these positions that's enough: Stockfish is the one
  that's losing. As a test I let limited versions of Stockfish play 10 of them each. One at about my
  rating (2200) won 3, held 2 for over 80 moves and lost the win in 5. One at 1700 won 3. Hard but doable.
- **No weaker setting.** I should win because I played well, not because the opponent blundered back.
  The same search also judges my moves, which needs full strength.
- **One Stockfish for everything.** If another tab takes it, the search is tried again, up to 3 times.
  Playouts wait for each other, so two of them can't keep stopping each other. After that the page
  says Stockfish is busy and keeps my move on the board to send again.

## When it ends
The server decides, never the page. It's won by:
- checkmate,
- Stockfish resigning: the position was as good as won (97.5%, about 10 pawns) after 3 of my moves in a row,
- still clearly winning after 40 moves. Some positions can be held forever against perfect defense.
  In the test above 2 of 20 went past 80 moves, too long for one exercise.

It isn't won by a checkmate against me, any draw, resigning, or having no better than an even position
after 2 of my moves in a row. There's no point in playing on for a draw then. It takes 2 so that one
shallow search can't end a game. Draws by repetition and the 50-move rule happen by themselves, like
on Chess.com, and the moves of the real game count.

In the test the 20 games took 3 to 81 moves, and half of them 15 or fewer.

## Afterwards
Which move gave away the most, what was better there, and arrow keys to step through with the eval.
"Try again from there" starts right before that move and isn't saved. "Start over" is saved, but only
the first try while it's new or due changes the schedule.

No eval is shown while playing, since knowing when it drops is most of the skill.

## What is saved
- `playout_progress`: when it comes back. A miss comes back the next day. A win rests 7 days, then 30.
  That's longer than for puzzles (3, 7, 21), because a whole game is quickly remembered and takes
  minutes to repeat.
- `playouts`: every finished one with its moves. It's also what counts for the streak.
- An exercise is **its game**. The starting ply is worked out from the evals, so a new analysis can
  move it. Once tried, the ply is saved and stays the same.
- One that isn't finished saves nothing and stays due. The browser tab remembers it over a reload.

## In today's session
One position every third day, **instead of** the lost game to review, since both take around 5 minutes and
the session should stay around 15. A lost game I already reviewed that day stays on the list.

## Left out
- **A clock.** With the 12 seconds I really had it would only train mouse speed, and clock training is
  its own feature. The page shows how much time I had.
- **Won games** where I was winning, and **positions I'm losing** (defending). Both work the same way if
  they're wanted later.
- **Showing the eval while playing, and taking moves back.** Both take away the point.
- **Starting it from a review.** It would be useful, but the review page is changed by other features.
