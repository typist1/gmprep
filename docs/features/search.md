# Finding a game

The game list has a search box for the opponent or the opening, "Lost on time" among the results, and
"Not reviewed".

## Is it worth it?
Yes. The list shows 50 of 300 games at a time and grows by about 20 a day by itself, and it could only
be filtered by type and result. In my games:
- 288 different opponents, so finding one meant scrolling.
- 145 opening names, but a word like "caro" covers what I mean by an opening.
- 65 of the losses were on time, about half. Those are worth looking at together. The other endings
  aren't: a list of resigned or checkmated games answers no question I have.
- Almost no game is marked reviewed yet, so "Not reviewed" barely narrows the list today. It gets useful
  with each review, and together with "Lost".

## Decisions
- **One box.** It searches what a row shows: the opponent, and the opening's name (or its code if there is
  no name). My own name isn't searched, since it's in every game.
- **Every word has to match, in any order,** so "alapin sicilian" and "sicilian alapin" find the same.
- **Spelling is evened out.** Chess.com writes "Caro Kann" and "Queens Gambit", Lichess "Caro-Kann" and
  "Queen's Gambit". Hyphens, apostrophes, accents and capitals don't matter.
- **No `like`.** The words are looked for with `strpos`, so `%` and `_` (common in usernames) are normal
  characters and nothing needs escaping.
- **No index and no migration.** A search takes about 25 ms with 300 games.
- **The filters are in the address.** Back from a review returns to the same list, and a filtered list can
  be linked to. Changing one replaces the address, so Back leaves the list instead of undoing filters.
- **The scroll position belongs to an address.** Coming back to a different list starts at the top.
- **The result is a menu now** instead of four buttons. With five results the buttons no longer fit next to
  the search, or on a phone.
- **A refresh loads every row on screen again.** Before, it kept old rows it no longer got. With "Not
  reviewed", a game I had just reviewed would have stayed, at the bottom.
- "27 of 300 games" only shows while something is filtered.

## Left out
- Searching by rating, date or notes. Notes have their own page.
- Marking the matching letters. The rows are short enough to see why they match.
- The names from `opening_names.tsv` used on the Openings page. The list shows the site's own names, and
  finding a game by a name that isn't on its row would be confusing.
