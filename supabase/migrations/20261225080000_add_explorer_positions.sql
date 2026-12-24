-- What other players play in a position, kept so Lichess isn't asked twice. It says nothing
-- about anybody here, so all users share it.
create table public.explorer_positions (
  position    text not null,               -- the first four FEN fields
  players     text not null,               -- 'masters', or 'blitz 2000,2200' (types, rating groups)
  answer      jsonb not null check (jsonb_typeof(answer) = 'object'), -- see app/explorer.py
  fetched_at  timestamptz not null default now(),
  primary key (position, players)
);

alter table public.explorer_positions enable row level security;
