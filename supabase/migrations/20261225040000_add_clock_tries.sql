-- Positions a user once thought long about, decided again with little time. One try each.
create table public.clock_tries (
  user_id        uuid not null references auth.users (id) on delete cascade,
  move_id        bigint not null references public.moves (id) on delete cascade,
  move_tried     text,                     -- uci, null = the time ran out
  good           boolean not null,
  seconds        real not null check (seconds >= 0),
  tried_at       timestamptz not null default now(),
  primary key (user_id, move_id)
);

create index clock_tries_move_idx on public.clock_tries (move_id);

alter table public.clock_tries enable row level security;
