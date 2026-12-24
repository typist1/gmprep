-- The first try at each repertoire move on each day. Never edited. When a move comes back
-- is worked out from these and the user's games, so it isn't stored.
create table public.drill_tries (
  user_id   uuid not null references auth.users (id) on delete cascade,
  position  text not null,                 -- the first four FEN fields
  move      text not null check (move ~ '^[a-h][1-8][a-h][1-8][qrbn]?$'),    -- the right one, uci
  day       date not null,                 -- the user's own calendar day
  played    text check (played ~ '^[a-h][1-8][a-h][1-8][qrbn]?$'),  -- null = asked to see it
  tried_at  timestamptz not null default now(),
  primary key (user_id, position, move, day)
);

alter table public.drill_tries enable row level security;
