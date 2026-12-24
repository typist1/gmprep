-- Winning positions from games that weren't won, played out against Stockfish.

-- When each one comes back. No row = not tried yet. There is one per game, and `ply` is the
-- move it starts at: saved, because a new analysis could pick another one.
create table public.playout_progress (
  user_id        uuid not null references auth.users (id) on delete cascade,
  game_id        bigint not null references public.games (id) on delete cascade,
  ply            int not null check (ply >= 1),
  next_due       date not null,
  interval_days  int not null check (interval_days >= 1),
  streak         int not null check (streak >= 0),
  primary key (user_id, game_id)
);

-- Every finished one. Never edited.
create table public.playouts (
  id          bigint generated always as identity primary key,
  user_id     uuid not null references auth.users (id) on delete cascade,
  game_id     bigint not null references public.games (id) on delete cascade,
  ply         int not null check (ply >= 1),
  moves       text[] not null,       -- uci, both sides, from the starting position
  ended       text not null,         -- the names are in app/playout.py
  converted   boolean not null,
  played_at   timestamptz not null default now()
);

create index playout_progress_game_idx on public.playout_progress (game_id);
create index playouts_user_idx on public.playouts (user_id, played_at);
create index playouts_game_idx on public.playouts (game_id);

alter table public.playout_progress enable row level security;
alter table public.playouts         enable row level security;
