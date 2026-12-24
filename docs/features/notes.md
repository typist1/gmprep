# Notes and saved lines

I can write a short note on any move, or on the whole game, and keep one line I tried with it. The
note comes back with the answer when that mistake returns as a puzzle.

## Is it worth it?
My data can't prove it: 2 of my 300 games are marked as reviewed, I've done 6 of 310 puzzles, and no
imported game has a written comment. So there's no habit to support yet, only the reason to start
one: saying why I went wrong is a known way to learn, and the review had nowhere to say it. That
argues for something small that costs nothing when I don't use it:

- **Notes: yes.** One quiet "Add a note" under a move.
- **Saved lines: only as part of a note.** Stockfish's lines can always be worked out again, but not
  which line I was thinking of. A separate list of lines would need names, a place and its own
  buttons.
- **Asking "Why did you play it?" after each answer: no.** A typical game has 5 mistakes and some have
  14, so it would be asked and skipped all the time. It's the grey text in the empty box instead.

## Where it shows
- **Review:** at the end of what the panel says about a move. The starting position has the note on
  the whole game. Moves with a note have a small mark in the move list.
- **Puzzles:** below the answer. A note can be written there too, since that's when I know why.
- **Games > Your notes** (`#/notes`): everything I wrote, newest first, each leading to its move. I
  picked this over a filter in the game list. A filter gives games to open one by one, and what I
  want is to read my own reasons together and see the same one come back.

## Hiding the answer
- A puzzle's question says nothing about notes. The page only asks for them once the answer has come,
  and `game_id` isn't in `puzzles.QUESTION`, so it couldn't ask earlier.
- In a review, the note on a mistake I haven't solved is replaced by "Your note shows with the
  answer." A note written during this visit stays visible, or it would seem lost.
- A kept line is never added to the board's tree by itself. It would show up in the move list.
- Notes on other moves and on the game always show, even if I wrote the answer to a nearby mistake
  in one. The page can't know that. The same goes for the list of notes, which I open on purpose.

## Kept lines
- Tried moves still disappear, unless I press "Keep this line" on one.
- A line belongs to one of **my** moves: the one it replaces, or the one it answers. When I try a
  move of mine it's kept with the move I played there. When I try a reply of the opponent, with the
  move of mine before it.
- `line` starts from the position before the note's move. A line that follows the move includes it.
  That's also the puzzle's position, so it plays there without any conversion.
- One line per note. Another one replaces it, and the button says so.

## Never losing text
- It saves by itself: a moment after I stop typing, when I click away and when I leave the page.
- Until the server has it, the text is also in the browser (`notes/drafts.ts`). If saving fails or the
  tab closes, it's sent the next time that game's notes are opened.
- One save at a time per note, so an older text can't arrive last.
- If the notes don't load, nothing can be written. An empty box would replace a note I can't see.
- Deleting offers "Undo" until I go to another move.
- Arrow keys, F and N do nothing on the board while typing.

## Storage
- `notes` has one row per user, game and ply (0 = the whole game). It points to `user_games`, not to
  `mistakes` or `moves`: analyzing again changes mistakes, and two users can share a game.
- Plain text, up to 500 characters. React escapes it, and nothing may render it as HTML.
- An empty note without a line is deleted.

## Left out
- Several lines per note, names for lines, drawing arrows.
- Keeping a line in a puzzle. "See the full game" goes to where that works.
- Counting notes as practice or in Insights.
- Search. The browser's own works on the page.
- Notes in an exported PGN. gmPrep doesn't export games.
