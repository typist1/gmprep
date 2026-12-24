-- What a user wrote about a move, or about the whole game. Tied to the game and the ply instead
-- of to `mistakes`, which can change when a game is analyzed again.
create table public.notes (
  user_id     uuid not null,
  game_id     bigint not null,
  ply         int not null check (ply >= 0),    -- 0 = the whole game
  text        text not null default '' check (char_length(text) <= 500),
  -- A line they tried and kept, in uci, from the position before this move
  line        text[] not null default '{}' check (cardinality(line) <= 60),
  updated_at  timestamptz not null default now(),
  primary key (user_id, game_id, ply),
  foreign key (user_id, game_id) references public.user_games (user_id, game_id) on delete cascade,
  check (text <> '' or line <> '{}')
);

alter table public.notes enable row level security;
