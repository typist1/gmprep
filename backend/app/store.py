"""Reads and writes games. Every query for user data filters by user_id."""

from collections.abc import Iterable
from datetime import datetime
from uuid import UUID

from psycopg import Connection
from psycopg.types.json import Jsonb

from .analysis import clarity, motifs
from .sites.parse import ParsedGame

GAME_COLUMNS = (
    "source url white black white_rating black_rating result ended date_played base_time "
    "increment time_class rated opening_code opening_name ply_count pgn final_fen"
).split()

# One statement, so it is one transaction and one round trip to the database.
INSERT_GAME = f"""
with new_game as (
  insert into public.games ({", ".join(GAME_COLUMNS)})
  values ({", ".join(f"%({name})s" for name in GAME_COLUMNS)})
  on conflict (url) do nothing
  returning id
), link as (
  insert into public.user_games (user_id, game_id, account_id, color, imported_at)
  select %(user_id)s, id, %(account_id)s, %(color)s, coalesce(%(imported_at)s, now())
  from new_game
), new_moves as (
  insert into public.moves
    (game_id, ply, color, san, uci, fen_before, clock_seconds, time_spent)
  select new_game.id, m.ply, m.color, m.san, m.uci, m.fen_before, m.clock_seconds, m.time_spent
  from new_game, jsonb_to_recordset(%(moves)s) as m(
    ply int, color text, san text, uci text, fen_before text,
    clock_seconds real, time_spent real)
)
select id from new_game
"""


def list_accounts(conn: Connection, user_id: UUID) -> list[dict]:
    return conn.execute(
        "select id, site, username, last_synced, auto_import, auto_types from public.accounts"
        " where user_id = %s order by site, username",
        (user_id,),
    ).fetchall()


def get_or_create_account(
    conn: Connection, user_id: UUID, site: str, username: str, time_classes: Iterable[str]
) -> int:
    """The game types are only kept for a new account, as the ones it brings in by itself."""
    return conn.execute(
        "insert into public.accounts (user_id, site, username, auto_types)"
        " values (%s, %s, %s, %s)"
        " on conflict (user_id, site, username) do update set username = excluded.username"
        " returning id",
        (user_id, site, username.lower(), sorted(time_classes)),
    ).fetchone()["id"]


def mark_synced(conn: Connection, user_id: UUID, account_id: int) -> None:
    """After the first import, games older than its newest one were left out on purpose.
    Later imports don't move `sync_from`, since they can leave gaps."""
    conn.execute(
        "update public.accounts a set last_synced = now(),"
        " sync_from = case when a.last_synced is null then greatest(a.sync_from, ("
        "   select max(g.date_played) from public.user_games ug"
        "   join public.games g on g.id = ug.game_id"
        "   where ug.user_id = a.user_id and ug.account_id = a.id)) else a.sync_from end"
        " where a.id = %s and a.user_id = %s",
        (account_id, user_id),
    )


def saved_urls(conn: Connection, user_id: UUID) -> set[str]:
    rows = conn.execute(
        "select g.url from public.games g join public.user_games ug on ug.game_id = g.id"
        " where ug.user_id = %s and g.url is not null",
        (user_id,),
    )
    return {row["url"] for row in rows}


def save_game(
    conn: Connection,
    user_id: UUID,
    game: ParsedGame,
    color: str,
    account_id: int | None = None,
    imported_at: datetime | None = None,
) -> bool:
    """Returns True if this game is new to the user.

    Give every game of one import the same `imported_at`, so the list keeps them together.
    """
    if game.url is None and _has_same_pgn(conn, user_id, game.pgn):
        return False
    values = {name: getattr(game, name) for name in GAME_COLUMNS}
    values |= {
        "user_id": user_id,
        "account_id": account_id,
        "color": color,
        "imported_at": imported_at,
        "moves": Jsonb(game.moves),
    }
    if conn.execute(INSERT_GAME, values).fetchone():
        return True
    return _link_existing(conn, user_id, game.url, color, account_id, imported_at)


def _has_same_pgn(conn: Connection, user_id: UUID, pgn: str) -> bool:
    row = conn.execute(
        "select 1 from public.games g join public.user_games ug on ug.game_id = g.id"
        " where ug.user_id = %s and g.url is null and g.pgn = %s limit 1",
        (user_id, pgn),
    ).fetchone()
    return row is not None


def _link_existing(
    conn: Connection,
    user_id: UUID,
    url: str,
    color: str,
    account_id: int | None,
    imported_at: datetime | None,
) -> bool:
    with conn.transaction():
        # The lock stops two users joining the same game from missing each other.
        game = conn.execute(
            "select id, status from public.games where url = %s for update", (url,)
        ).fetchone()
        side_covered = conn.execute(
            "select 1 from public.user_games where game_id = %s and color = %s limit 1",
            (game["id"], color),
        ).fetchone()
        added = conn.execute(
            "insert into public.user_games (user_id, game_id, account_id, color, imported_at)"
            " values (%s, %s, %s, %s, coalesce(%s, now())) on conflict do nothing returning game_id",
            (user_id, game["id"], account_id, color, imported_at),
        ).fetchone()
        if added and not side_covered and game["status"] == "second":
            # Pass 2 hasn't covered this side yet, so let it run again.
            conn.execute(
                "update public.games set status = 'first' where id = %s", (game["id"],)
            )
    return added is not None


def analysis_progress(conn: Connection, user_id: UUID) -> dict:
    """`analyzed` games are done with pass 1, `checked` ones with pass 2 as well.

    Move counts are about pass 1. `working` is about the worker itself.
    """
    return conn.execute(
        "with mine as ("
        "  select g.id, g.status, g.ply_count from public.games g"
        "  join public.user_games ug on ug.game_id = g.id where ug.user_id = %s"
        ") select"
        " count(*) filter (where status = 'pending') as pending,"
        " count(*) filter (where status in ('first', 'second')) as analyzed,"
        " count(*) filter (where status = 'second') as checked,"
        " count(*) filter (where status = 'failed') as failed,"
        " coalesce(sum(ply_count) filter (where status <> 'failed'), 0)::int as moves_total,"
        " (coalesce(sum(ply_count) filter (where status in ('first', 'second')), 0)"
        "  + (select count(*) from public.moves m join mine p on p.id = m.game_id"
        "     where p.status = 'pending'"
        "     and (m.cp_after is not null or m.mate_after is not null)))::int as moves_done,"
        " exists (select 1 from public.games"
        "         where claimed_at > now() - interval '2 minutes') as working"
        " from mine",
        (user_id,),
    ).fetchone()


# From the user's side, so it depends on the color they played.
OUTCOME = """case when g.result = 'draw' then 'draw'
  when g.result = ug.color then 'won' else 'lost' end"""

# Chess.com writes "Caro Kann" and "Queens Gambit", Lichess "Caro-Kann" and "Queen's Gambit",
# and "Grünfeld" is rarely typed with its dots. All of them should be found either way.
PLAIN = """translate(lower({}),
  'áàâäãåçćčéèêëíìîïñóòôöõøúùûüý-''’', 'aaaaaaccceeeeiiiinoooooouuuuy ')"""
SHOWN = """concat_ws(' ', case ug.color when 'white' then g.black else g.white end,
  coalesce(g.opening_name, g.opening_code))"""

# Every word has to be in the opponent's name or the opening, in any order. strpos takes
# % and _ as they are, unlike `like`.
MATCHES = f"""(%(time_class)s::text is null or g.time_class = %(time_class)s)
  and (%(outcome)s::text is null or {OUTCOME} = %(outcome)s)
  and (not %(on_time)s or g.ended = 'timeout')
  and (not %(unreviewed)s or ug.reviewed_at is null)
  and not exists (select 1 from unnest(string_to_array({PLAIN.format("%(search)s::text")}, ' ')) word
    where strpos({PLAIN.format(SHOWN)}, word) = 0)"""

GAMES_PAGE = f"""
select g.id, g.source, g.url, g.white, g.black, g.white_rating, g.black_rating, g.result,
  g.ended, g.date_played, g.base_time, g.increment, g.time_class, g.rated, g.opening_code,
  g.opening_name, g.ply_count, g.status, g.white_accuracy, g.black_accuracy, ug.color,
  ug.reviewed_at is not null as reviewed,
  mine.blunders, mine.mistakes, mine.inaccuracies
from public.user_games ug
join public.games g on g.id = ug.game_id
cross join lateral (
  select count(*) filter (where m.label = 'blunder') as blunders,
    count(*) filter (where m.label = 'mistake') as mistakes,
    count(*) filter (where m.label = 'inaccuracy') as inaccuracies
  from public.moves m where m.game_id = g.id and m.color = ug.color
) mine
where ug.user_id = %(user_id)s and {MATCHES}
order by ug.imported_at desc, g.date_played desc nulls last, g.id desc
limit %(limit)s offset %(offset)s
"""

GAMES_TOTALS = f"""
select count(*) as all_games,
  count(*) filter (where {MATCHES}) as total,
  coalesce(array_agg(distinct g.time_class) filter (where g.time_class is not null), '{{}}')
    as time_classes
from public.user_games ug join public.games g on g.id = ug.game_id
where ug.user_id = %(user_id)s
"""


def list_games(
    conn: Connection,
    user_id: UUID,
    limit: int,
    offset: int,
    time_class: str | None = None,
    outcome: str | None = None,
    on_time: bool = False,
    unreviewed: bool = False,
    search: str = "",
) -> dict:
    """One page of games. `total` counts the ones that match the filters, while
    `all_games` and `time_classes` cover everything the user has."""
    values = {
        "user_id": user_id,
        "limit": limit,
        "offset": offset,
        "time_class": time_class,
        "outcome": outcome,
        "on_time": on_time,
        "unreviewed": unreviewed,
        "search": search,
    }
    totals = conn.execute(GAMES_TOTALS, values).fetchone()
    return {**totals, "games": conn.execute(GAMES_PAGE, values).fetchall()}


def get_game(conn: Connection, user_id: UUID, game_id: int) -> dict | None:
    """One game with its moves. Better moves are only included for the user's own side."""
    game = conn.execute(
        "select g.id, g.source, g.url, g.white, g.black, g.white_rating, g.black_rating,"
        " g.result, g.ended, g.date_played, g.base_time, g.increment, g.time_class, g.rated,"
        " g.opening_code, g.opening_name, g.status, g.error, g.white_accuracy,"
        " g.black_accuracy, ug.color, ug.reviewed_at is not null as reviewed"
        " from public.user_games ug join public.games g on g.id = ug.game_id"
        " where ug.user_id = %s and g.id = %s",
        (user_id, game_id),
    ).fetchone()
    if game is None:
        return None
    game["moves"] = conn.execute(
        "select m.ply, m.color, m.san, m.uci, m.clock_seconds, m.time_spent, m.cp_before,"
        " m.mate_before, m.cp_after, m.mate_after, m.best_move, m.win_before, m.win_after,"
        " m.win_lost, m.label, m.phase, mi.top_moves, mi.punishing_line,"
        " m.fen_before, mi.eval_by_depth"
        " from public.moves m"
        " left join public.mistakes mi on mi.move_id = m.id and m.color = %s"
        " where m.game_id = %s order by m.ply",
        (game["color"], game_id),
    ).fetchall()
    earlier = None
    for move in game["moves"]:
        move["clarity"] = clarity.classify(*(move[name] for name in clarity.INPUTS))
        move["fen_earlier"], earlier = earlier, move["fen_before"]
        move["tactics"] = motifs.tactics(*(move[name] for name in motifs.INPUTS))
        for name in ("fen_before", "fen_earlier", "eval_by_depth"):
            del move[name]  # only needed for those
    return game


def raise_priority(conn: Connection, user_id: UUID, game_id: int) -> None:
    """Moves an unfinished game to the front of the worker's queue."""
    conn.execute(
        "update public.games g set priority = 1 + (select max(priority) from public.games"
        "   where status in ('pending', 'first'))"
        " where g.id = %s and g.status in ('pending', 'first') and exists ("
        "   select 1 from public.user_games ug where ug.game_id = g.id and ug.user_id = %s)",
        (game_id, user_id),
    )


def set_reviewed(conn: Connection, user_id: UUID, game_id: int, reviewed: bool) -> bool:
    """Returns False if the user doesn't have this game."""
    row = conn.execute(
        "update public.user_games set reviewed_at = case when %s then now() end"
        " where user_id = %s and game_id = %s returning game_id",
        (reviewed, user_id, game_id),
    ).fetchone()
    return row is not None


def get_mistake(conn: Connection, user_id: UUID, game_id: int, ply: int) -> dict | None:
    """One of the user's own checked mistakes, with the moves that led to it."""
    mistake = conn.execute(
        "select m.uci, m.color, m.label, m.cp_after, m.mate_after, m.win_after,"
        " mi.top_moves, mi.punishing_line"
        " from public.user_games ug"
        " join public.moves m on m.game_id = ug.game_id and m.color = ug.color"
        " join public.mistakes mi on mi.move_id = m.id"
        " where ug.user_id = %s and ug.game_id = %s and m.ply = %s and m.label <> 'good'",
        (user_id, game_id, ply),
    ).fetchone()
    if mistake is None:
        return None
    before = conn.execute(
        "select uci from public.moves where game_id = %s and ply < %s order by ply",
        (game_id, ply),
    )
    return {**mistake, "moves_before": [row["uci"] for row in before]}
