-- The move a user means to play in a position. One move per position, so "did I play my move?"
-- always has one answer. The side to move is the user's color.
create table public.repertoire (
  user_id   uuid not null references auth.users (id) on delete cascade,
  position  text not null,                 -- the first four FEN fields
  move      text not null check (move ~ '^[a-h][1-8][a-h][1-8][qrbn]?$'),  -- uci
  saved_at  timestamptz not null default now(),
  primary key (user_id, position)
);

alter table public.repertoire enable row level security;
