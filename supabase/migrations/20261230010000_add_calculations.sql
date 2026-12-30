-- Hard positions from the users' own games, for "Calculate". Found by the worker.
create table public.hard_positions (
  move_id    bigint primary key references public.moves (id) on delete cascade,
  depth      int not null,
  top_moves  jsonb not null check (jsonb_typeof(top_moves) = 'array')
);

-- Which sides of which games were searched for them, also when nothing was found.
create table public.hard_searches (
  game_id      bigint not null references public.games (id) on delete cascade,
  color        text not null check (color in ('white', 'black')),
  searched_at  timestamptz not null default now(),
  primary key (game_id, color)
);

-- What a user wrote down before seeing the answer. The first try only, never edited.
create table public.calculations (
  user_id     uuid not null references auth.users (id) on delete cascade,
  move_id     bigint not null references public.moves (id) on delete cascade,
  candidates  text[] not null default '{}',   -- uci
  line        text[] not null default '{}',   -- uci, both sides. Empty = asked for the answer
  verdict     text check (verdict in ('winning', 'better', 'even', 'worse', 'losing')),
  found       boolean not null,               -- whether the first move was right
  held        boolean not null,               -- whether the whole line was
  seconds     real not null check (seconds >= 0),
  tried_at    timestamptz not null default now(),
  primary key (user_id, move_id),
  check ((line = '{}') = (verdict is null)),
  check (found or not held)
);

create index calculations_move_idx on public.calculations (move_id);

alter table public.hard_positions enable row level security;
alter table public.hard_searches enable row level security;
alter table public.calculations enable row level security;
