-- Lets a linked account bring in new games by itself.
alter table public.accounts
  add column auto_import boolean not null default true,
  -- Which kinds of games. Starts as what was ticked in the account's first import.
  add column auto_types text[] not null default '{bullet,blitz,rapid}'
    check (cardinality(auto_types) > 0
      and auto_types <@ '{bullet,blitz,rapid,classical,daily}'::text[]),
  -- Look for games that ended after this. Older ones were brought in or left out on purpose.
  add column sync_from timestamptz not null default now() - interval '2 days',
  -- The last time gmPrep looked by itself. null = look as soon as possible.
  add column checked_at timestamptz,
  -- There were too many new games at once, so older ones are still to come.
  add column behind boolean not null default false;

-- Accounts linked so far go on from their newest saved game, with the kinds they have.
with saved as (
  select ug.account_id, max(g.date_played) as newest,
    array_agg(distinct g.time_class) filter (where g.time_class is not null) as types
  from public.user_games ug join public.games g on g.id = ug.game_id
  group by ug.account_id
)
update public.accounts a
set sync_from = coalesce(saved.newest, a.sync_from), auto_types = coalesce(saved.types, a.auto_types)
from saved where saved.account_id = a.id;
