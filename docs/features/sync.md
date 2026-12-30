# Import new games by itself

While gmPrep is open, new games from my linked accounts come in without the import popup.
Code: `backend/app/features/importing/syncing.py`, `frontend/src/features/importing/`.

**Worth it?** Yes. In my data there were 18 to 31 games on each of the 8 busiest days, so a hand
import is out of date by the evening, and every other feature works from the saved games.

## How it works
- The page asks `/api/sync` when it opens and every 5 minutes. The server looks at each account at
  most every 30 minutes, so most questions end there.
- It uses the same `run_import` as a hand import. Every game of one check gets the same
  `imported_at`, so they stay together in the list.
- The slim bar shows only once there is a new game. A check that finds nothing changes nothing.
  A failure is one small grey line, gone after the next check that works.

## Decisions
- **Where to start: `accounts.sync_from`, not `last_synced`.** Any hand import sets `last_synced`,
  even one for a week in 2020. `sync_from` means "older games are here or were left out on purpose".
  Only a complete check moves it forward, to 2 days before that check, because Chess.com can share
  a game a day late. Games seen twice are recognized by their url.
- **A new account starts at its newest game**, or 2 days back if its first import was of old games.
  So importing my last 5 games doesn't bring in the 40 before them.
- **Game types are stored (`auto_types`).** They start as what was ticked in the first import, and
  after that only the popup changes them. Working them out from the saved games would miss a type I
  ticked but hadn't played yet, and one odd hand import would change them for good. Accounts from
  before this feature start with the types of their saved games.
- **At most 50 games per check**, about two busy days, newest first. If there are more, the account
  is `behind`: `sync_from` stays and the next part waits until everything is analyzed. So all of
  them come, but the queue never fills up with hundreds. The page says so.
- **Never two at once.** One lock per user covers hand and automatic imports. An automatic one gives
  up, a hand one waits its turn. Claiming accounts is one SQL statement, so it holds with a second
  server too.
- **Closing the page stops the check.** What was saved stays, and the next visit goes on right away.
- **Off per account**, at the bottom of the import popup, for a friend's username. Turning it on
  again catches up on the games since.

## Limits
- While `behind`, the very newest games wait too, and with the worker off nothing more comes.
- Later parts are older games but a newer import, so they show above the first part.
- Lichess filters by when a game started. A correspondence game that began over 2 days before the
  last check isn't found. Import it by hand.
- A second open tab gets no word of games the first one brought in until it is reloaded.
- Left out: checking while the app is closed, and a setting for how often or how many.
