-- gmPrep schema. NULL means "missing from the source" or "not analyzed yet".
-- cp/mate values are from White's side. win_* values are 0-100 from the mover's side.

-- Linked chess.com / Lichess usernames
create table public.accounts (
  id           bigint generated always as identity primary key,
  user_id      uuid not null references auth.users (id) on delete cascade,
  site         text not null check (site in ('chess.com', 'lichess')),
  username     text not null check (username <> '' and username = lower(username)),
  last_synced  timestamptz,
  unique (user_id, site, username)
);

-- One row per game, shared by every user who played in it
create table public.games (
  id                 bigint generated always as identity primary key,
  source             text not null check (source in ('chess.com', 'lichess', 'pgn')),
  url                text unique,          -- null only for pasted PGNs with no link
  white              text,                 -- null = anonymous
  black              text,
  white_rating       int,
  black_rating       int,
  result             text not null check (result in ('white', 'black', 'draw')),
  ended              text,                 -- checkmate, resigned, timeout, stalemate...
  date_played        timestamptz,
  base_time          int check (base_time >= 0),   -- seconds, null for daily
  increment          int check (increment >= 0),   -- seconds, null for daily
  time_class         text check (time_class in ('bullet', 'blitz', 'rapid', 'classical', 'daily')),
  rated              boolean,
  opening_code       text,
  opening_name       text,
  ply_count          int not null check (ply_count > 0),
  pgn                text not null,
  final_fen          text not null,

  -- analysis state
  status             text not null default 'pending'
                     check (status in ('pending', 'first', 'second', 'failed')),
  priority           int not null default 0,       -- higher runs sooner
  claimed_at         timestamptz,                  -- null = free to take
  error              text,                         -- why it failed
  stockfish_version  text,
  first_depth        int,
  second_depth       int,
  white_accuracy     real check (white_accuracy between 0 and 100),
  black_accuracy     real check (black_accuracy between 0 and 100),
  created_at         timestamptz not null default now()
);

-- Which user played which side
create table public.user_games (
  user_id     uuid not null references auth.users (id) on delete cascade,
  game_id     bigint not null references public.games (id) on delete cascade,
  account_id  bigint references public.accounts (id) on delete set null,  -- null for pasted PGNs
  color       text not null check (color in ('white', 'black')),
  primary key (user_id, game_id)
);

-- One row per ply, both players
create table public.moves (
  id             bigint generated always as identity primary key,
  game_id        bigint not null references public.games (id) on delete cascade,
  ply            int not null check (ply >= 1),
  color          text not null check (color in ('white', 'black')),
  san            text not null,
  uci            text not null,
  fen_before     text not null,
  clock_seconds  real check (clock_seconds >= 0),
  time_spent     real check (time_spent >= 0),

  -- filled in by pass 1; not analyzed yet = cp_after and mate_after both null
  cp_before      int,
  mate_before    int,
  cp_after       int,
  mate_after     int,                      -- 0 = this move was checkmate
  best_move      text,                     -- uci
  win_before     real check (win_before between 0 and 100),
  win_after      real check (win_after between 0 and 100),
  win_lost       real check (win_lost between 0 and 100),
  label          text check (label in ('good', 'inaccuracy', 'mistake', 'blunder')),
  phase          text check (phase in ('opening', 'middlegame', 'endgame')),

  unique (game_id, ply),
  check ((ply % 2 = 1) = (color = 'white')),
  check (cp_before is null or mate_before is null),
  check (cp_after is null or mate_after is null)
);

-- One row per bad move, created by pass 2. All moves inside the JSON are uci.
create table public.mistakes (
  id              bigint generated always as identity primary key,
  game_id         bigint not null references public.games (id) on delete cascade,
  move_id         bigint not null unique references public.moves (id) on delete cascade,
  punishing_line  jsonb not null default '[]' check (jsonb_typeof(punishing_line) = 'array'),
  top_moves       jsonb not null check (jsonb_typeof(top_moves) = 'array'),
  eval_by_depth   jsonb check (jsonb_typeof(eval_by_depth) = 'object'),
  is_puzzle       boolean not null default false
);

-- When each puzzle comes back. No row = the user hasn't tried it yet.
create table public.puzzle_progress (
  user_id        uuid not null references auth.users (id) on delete cascade,
  mistake_id     bigint not null references public.mistakes (id) on delete cascade,
  next_due       date not null,
  interval_days  int not null default 1 check (interval_days >= 1),
  streak         int not null default 0 check (streak >= 0),
  primary key (user_id, mistake_id)
);

-- Every puzzle try. Never edited.
create table public.attempts (
  id             bigint generated always as identity primary key,
  user_id        uuid not null references auth.users (id) on delete cascade,
  mistake_id     bigint not null references public.mistakes (id) on delete cascade,
  move_tried     text not null,            -- uci
  win_percent    real check (win_percent between 0 and 100),
  correct        boolean not null,
  seconds_taken  real check (seconds_taken >= 0),
  attempted_at   timestamptz not null default now()
);

create index games_queue_idx on public.games (status, priority desc, date_played desc nulls last);
create index user_games_game_idx on public.user_games (game_id);
create index user_games_account_idx on public.user_games (account_id);
create index mistakes_game_idx on public.mistakes (game_id);
create index puzzle_progress_due_idx on public.puzzle_progress (user_id, next_due);
create index puzzle_progress_mistake_idx on public.puzzle_progress (mistake_id);
create index attempts_user_mistake_idx on public.attempts (user_id, mistake_id);
create index attempts_mistake_idx on public.attempts (mistake_id);

-- RLS on with no policies: browsers get nothing, only the backend can read or write.
alter table public.accounts        enable row level security;
alter table public.games           enable row level security;
alter table public.user_games      enable row level security;
alter table public.moves           enable row level security;
alter table public.mistakes        enable row level security;
alter table public.puzzle_progress enable row level security;
alter table public.attempts        enable row level security;