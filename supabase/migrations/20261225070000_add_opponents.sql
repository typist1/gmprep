-- Players the user prepares for. Their games stay in here, away from `games`, so they are never
-- analyzed and never count as the user's own.
create table public.opponents (
  id          bigint generated always as identity primary key,
  user_id     uuid not null references auth.users (id) on delete cascade,
  site        text not null check (site in ('chess.com', 'lichess')),
  username    text not null check (username = lower(username)),
  name        text not null,               -- the way they write it
  fetched_at  timestamptz not null default now(),
  -- Their newest games, replaced as a whole. The fields are in app/opponents/fetch.py.
  games       jsonb not null check (jsonb_typeof(games) = 'array'),
  unique (user_id, site, username)
);

alter table public.opponents enable row level security;
