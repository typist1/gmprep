-- When a user imported each game, and when they reviewed it (null = not yet).
-- Every game of one import gets the same imported_at.
alter table public.user_games
  add column imported_at timestamptz not null default now(),
  add column reviewed_at timestamptz;

-- Games saved so far: a gap of over 5 minutes between two saves means a new import.
with gaps as (
  select ug.user_id, ug.game_id, g.created_at,
    coalesce(g.created_at - lag(g.created_at) over w > interval '5 minutes', true) as starts
  from public.user_games ug join public.games g on g.id = ug.game_id
  window w as (partition by ug.user_id order by g.created_at, g.id)
), batches as (
  select user_id, game_id, created_at,
    count(*) filter (where starts) over (partition by user_id order by created_at, game_id) as batch
  from gaps
), starts as (
  select user_id, game_id, min(created_at) over (partition by user_id, batch) as imported_at
  from batches
)
update public.user_games ug set imported_at = s.imported_at
from starts s where s.user_id = ug.user_id and s.game_id = ug.game_id;
