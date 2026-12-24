# gmPrep style guide

Read this before any frontend work. The `design/` folder has a picture and the exact HTML/CSS of each page built from these rules: `review`, `games`, `import`, `puzzle` and `puzzle-solved`. Match the spacing, weight and calm, but build it with our React components instead of copying the HTML.

## The feel
A quiet study room with a chessboard in it. The board is the only loud thing on screen. Everything else is a scoresheet next to it: compact, lined up, easy to scan.

- **Board first.** It's the biggest thing on the page and never moves or resizes when you step through a game.
- **Color means move quality.** Red, orange and yellow are only for blunders, mistakes and inaccuracies.
- **Instant.** Arrow keys respond right away. Never make the user wait for an animation.
- **One thing to look at.** Each screen has one main action. Everything else steps back.

## Tokens
Dark only for now. Run `npm install @fontsource-variable/atkinson-hyperlegible-next` in `frontend/`. These go in `src/index.css` using shadcn's token names. Never write a raw hex value or a Tailwind palette color (`bg-gray-800`) in a component. If a color is missing, add a token.

```css
@import "@fontsource-variable/atkinson-hyperlegible-next";

:root {
  --radius: 0.5rem;
  --background: #161b26;          /* page */
  --foreground: #e9edf5;
  --card: #1e2533;                /* side panel */
  --card-foreground: #e9edf5;
  --popover: #2a3447;
  --popover-foreground: #e9edf5;
  --primary: #8fb4ff;             /* main action, focus, current move */
  --primary-foreground: #10203f;
  --secondary: #2a3447;           /* other buttons */
  --secondary-foreground: #e9edf5;
  --muted: #2a3447;
  --muted-foreground: #a3aec2;
  --accent: #2a3447;              /* hover background, not the blue */
  --accent-foreground: #e9edf5;
  --destructive: #ff7b7b;
  --border: #2f3a4e;              /* dividers */
  --input: #6b7a96;               /* form field outlines */
  --ring: #8fb4ff;

  --blunder: #ff7b7b;
  --mistake: #ff9f5a;
  --inaccuracy: #f2cf5b;
  --best: #5ccba0;
  --board-light: #f2e2c4;         /* maple */
  --board-dark: #c49a6c;
  --board-highlight: #e8c23c90;   /* last move */
  --board-ink: #0d111a;           /* Black's side of the eval bar, text on badges */
}

@theme inline {
  --font-sans: "Atkinson Hyperlegible Next Variable", system-ui, sans-serif;
  --color-blunder: var(--blunder);
  --color-mistake: var(--mistake);
  --color-inaccuracy: var(--inaccuracy);
  --color-best: var(--best);
  --color-board-light: var(--board-light);
  --color-board-dark: var(--board-dark);
  --color-board-ink: var(--board-ink);
  --color-board-highlight: var(--board-highlight);
}
```

Keep the `@theme inline` lines shadcn already generated and add these to them. If shadcn made a `.dark` block, delete it so it can't override these.

## Color rules
| Label | Symbol | Token |
|---|---|---|
| Blunder | `??` | `blunder` |
| Mistake | `?` | `mistake` |
| Inaccuracy | `?!` | `inaccuracy` |
| Good | none | no color, plain text |
| Engine's best move, correct answer | arrow or check icon | `best` |

- Always show the symbol or word with the color, since some people can't tell these colors apart.
- Good moves get no badge. Most moves are good, and marking all of them hides the ones that matter.
- Color the text or a small mark. Never fill a whole card or row with a label color.
- Blue (`primary`) means "you can act on this" or "you are here." One blue button per screen.
- Wins and losses are words (Won, Lost, Draw), not green and red.

## Type
One font: **Atkinson Hyperlegible Next**. It's designed so similar characters like `B` and `8` or `l` and `1` don't get mixed up, which matters for chess notation.

| Use | Size / line height | Weight |
|---|---|---|
| Page title | 24 / 32 | 600 |
| Verdict ("Nxf7 is a blunder") | 20 / 28 | 600 |
| Section heading | 16 / 24 | 600 |
| Body, moves, buttons | 15 / 22 | 400 or 500 |
| Labels, clocks, secondary info | 13 / 18 | 400 |

- Nothing smaller than 13px. Sentence case everywhere, no all caps.
- Use `tabular-nums` on every eval, clock, rating and percent so numbers don't jiggle.
- Make things stand out with weight or `muted-foreground` before making them bigger.

## Space and shape
- Only use 4, 8, 12, 16, 24, 32 and 48px.
- **Closer means related.** 8px inside a group, 24px between groups.
- Split sections with space first, then a background change, then a 1px `border`. Never all three.
- No cards inside cards. The side panel is one surface with sections in it.
- No shadows, except on popovers and dialogs. No gradients, glows or blurred glass.
- Radius: 8px for panels and buttons, 4px for small things like move highlights, 0 for the board.
- Controls next to each other are the same height: 36px normally, 44px on phones.

## Layouts

**Game review**
```text
[ top bar, 56px: gmPrep   Games   Puzzles                      ]
[eval][ opponent, clock          ][ verdict on this move       ]
[bar ][                          ][ best 2 moves with lines    ]
[    ][          board           ][ how it gets punished       ]
[    ][                          ][ move list (scrolls)        ]
[    ][ you, clock               ][ eval graph                 ]
                                  [ first prev next last  Next mistake ]
```
- Board size: `min(100dvh - 176px, 100vw - 480px)`. Side panel: 400px. Gap: 24px. Center the pair on wide screens.
- The verdict area keeps a fixed minimum height, so nothing below it jumps between moves.
- Only the move list scrolls, never the page. It keeps the current move in view.
- **Move list = scoresheet.** Columns: move number, White, Black. Rows are 32px. Each move has a thin bar showing time spent on it, so rushed moves are easy to spot. This is the app's signature detail, so keep everything around it plain.
- Eval bar: 16px wide, `board-light` from the bottom for White on `board-ink`. Flip it with the board.
- Eval graph: click to jump to a move. Put dots only on mistakes and blunders.

**Puzzles**
- Same layout, so the board is in the same spot. The panel says "White to move" and "Find something better than what you played", plus the game type, date, time left and time spent.
- Show no eval, label or hint until they answer.
- After answering: result, their move, the best move with its line, then "Next puzzle" as the blue button.

**Games list**
- Rows, not cards: opponent, result, time class, opening, date, and counts like `2 ??  1 ?`. The whole row is a link.
- Import and analysis progress is one slim bar at the top: "Analyzing 34 of 200 games". Finished games can be opened while it runs.

**Import**
- Form on the left (max 560px), linked accounts on the right, each with a "Get new games" button.
- Fields in order: site (Chess.com, Lichess, paste a PGN), username, time controls, which games. Then the blue "Import games" button.
- Blitz and Rapid are checked by default. Bullet is off.
- After importing, go straight to the games list, where the progress bar shows.

**Phone (under 768px)**
- Board at full width, verdict under it, then moves. The move buttons stick to the bottom of the screen.

## Board
- Squares use `board-light` and `board-dark` (maple). Use react-chessboard's default pieces.
- Last move: `board-highlight` over both squares. This yellow is only for squares, never for labels or text.
- Arrows: `best` for the best move, `blunder` for the punishing reply. Two arrows at most.
- Put the move symbol (`??`) in the corner of the square the piece landed on.
- Accept both dragging and click-to-move.

## Motion
- Pieces slide for 150ms. If the user presses the arrow key again, skip to the end.
- Hover and press: 100ms, color only. Dialogs: 150ms fade.
- Nothing bounces, slides in on page load or grows on hover.
- Turn it all off with `prefers-reduced-motion`.

## Behavior
- Keys: left/right to step, Home/End for start/finish, `F` to flip (plus a small flip icon by your name), `N` for the next mistake.
- Every clickable thing has hover, pressed, focus and disabled styles. Focus is a 2px `ring`.
- Show a loading state only after 200ms. Use skeletons shaped like the content, not a spinner over the page.
- Keep the current move in the URL, so refresh and back work.
- Icon-only buttons need a tooltip and an `aria-label`. Use Lucide icons, 18px.

## Words
- Plain and direct: "You had Bxf7+ here." Not "Suboptimal continuation detected."
- Never scold, never cheer. No exclamation marks or emoji.
- Buttons say what happens: "Import games", "Next puzzle". Not "Submit".
- Empty: "No games yet. Import some from Chess.com or Lichess." with the button right there.
- Error: say what broke and what to do. "Chess.com didn't respond. Your games so far are saved. Try again."
- Missing data: "No clock data", never a blank, `null` or `0:00`.

## Check before you finish
1. Squint: is the board first and the verdict second?
2. Step through 10 moves: did anything other than the board, highlights and text move?
3. Can you delete a border, box or label without losing anything? Delete it.
4. Does it work at 1440, 1024 and 390px wide, and with only the keyboard?
5. Search your changes for raw hex values and spacing that's not on the scale.
