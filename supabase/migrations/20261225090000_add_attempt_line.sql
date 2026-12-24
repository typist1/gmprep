-- Some puzzles go on after the first move. What was already played from the puzzle before this
-- try, both sides, in uci. Empty = it was the first move.
alter table public.attempts
  add column line text[] not null default '{}';
