-- The endgame trainer.

-- What Lichess's tablebase says about a position. It never changes and says nothing about
-- anybody here, so it's kept for good and all users share it.
create table public.tablebase_positions (
  position  text primary key,          -- the first four FEN fields
  answer    jsonb not null check (jsonb_typeof(answer) = 'object') -- see app/endgames/tablebase.py
);

-- The first try of each day at an endgame. Never edited. When it comes back is worked out
-- from these.
create table public.endgame_tries (
  user_id   uuid not null references auth.users (id) on delete cascade,
  position  text not null,             -- where it starts, the first four FEN fields
  day       date not null,             -- in the user's own calendar
  kept      boolean not null,          -- false once a move gave the result away
  moves     text[] not null,           -- uci, both sides
  tried_at  timestamptz not null default now(),
  primary key (user_id, position, day)
);

alter table public.tablebase_positions enable row level security;
alter table public.endgame_tries       enable row level security;
