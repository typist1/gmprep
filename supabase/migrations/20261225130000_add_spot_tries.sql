-- "Is it safe?": a move the user played, and whether they saw that it could be punished.
-- One try each.
create table public.spot_tries (
  user_id        uuid not null references auth.users (id) on delete cascade,
  move_id        bigint not null references public.moves (id) on delete cascade,
  unsafe         boolean not null,         -- what the answer was
  reply          text,                     -- uci, null = the user said it was safe
  found          boolean not null,         -- whether that reply punishes the move
  tried_at       timestamptz not null default now(),
  primary key (user_id, move_id),
  check (not found or (unsafe and reply is not null))
);

create index spot_tries_move_idx on public.spot_tries (move_id);

alter table public.spot_tries enable row level security;
