"""Reads and writes games. Every query for user data filters by user_id."""

from uuid import UUID

from psycopg import Connection
from psycopg.types.json import Jsonb

from .parse import ParsedGame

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
  insert into public.user_games (user_id, game_id, account_id, color)
  select %(user_id)s, id, %(account_id)s, %(color)s from new_game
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
        "select id, site, username, last_synced from public.accounts"
        " where user_id = %s order by site, username",
        (user_id,),
    ).fetchall()


def get_or_create_account(conn: Connection, user_id: UUID, site: str, username: str) -> int:
    return conn.execute(
        "insert into public.accounts (user_id, site, username) values (%s, %s, %s)"
        " on conflict (user_id, site, username) do update set username = excluded.username"
        " returning id",
        (user_id, site, username.lower()),
    ).fetchone()["id"]


def mark_synced(conn: Connection, user_id: UUID, account_id: int) -> None:
    conn.execute(
        "update public.accounts set last_synced = now() where id = %s and user_id = %s",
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
    conn: Connection, user_id: UUID, game: ParsedGame, color: str, account_id: int | None = None
) -> bool:
    """Returns True if this game is new to the user."""
    if game.url is None and _has_same_pgn(conn, user_id, game.pgn):
        return False
    values = {name: getattr(game, name) for name in GAME_COLUMNS}
    values |= {
        "user_id": user_id,
        "account_id": account_id,
        "color": color,
        "moves": Jsonb(game.moves),
    }
    if conn.execute(INSERT_GAME, values).fetchone():
        return True
    return _link_existing(conn, user_id, game.url, color, account_id)


def _has_same_pgn(conn: Connection, user_id: UUID, pgn: str) -> bool:
    row = conn.execute(
        "select 1 from public.games g join public.user_games ug on ug.game_id = g.id"
        " where ug.user_id = %s and g.url is null and g.pgn = %s limit 1",
        (user_id, pgn),
    ).fetchone()
    return row is not None


def _link_existing(
    conn: Connection, user_id: UUID, url: str, color: str, account_id: int | None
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
            "insert into public.user_games (user_id, game_id, account_id, color)"
            " values (%s, %s, %s, %s) on conflict do nothing returning game_id",
            (user_id, game["id"], account_id, color),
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


def list_games(conn: Connection, user_id: UUID, limit: int, offset: int) -> dict:
    total = conn.execute(
        "select count(*) as total from public.user_games where user_id = %s", (user_id,)
    ).fetchone()["total"]
    games = conn.execute(
        "select g.id, g.source, g.url, g.white, g.black, g.white_rating, g.black_rating,"
        " g.result, g.ended, g.date_played, g.base_time, g.increment, g.time_class, g.rated,"
        " g.opening_code, g.opening_name, g.ply_count, g.status, g.white_accuracy, g.black_accuracy, ug.color,"
        " (select count(*) from public.mistakes mi join public.moves m on m.id = mi.move_id"
        "  where mi.game_id = g.id and mi.is_puzzle and m.color = ug.color) as puzzles"
        " from public.user_games ug join public.games g on g.id = ug.game_id"
        " where ug.user_id = %s order by g.date_played desc nulls last, g.id desc"
        " limit %s offset %s",
        (user_id, limit, offset),
    ).fetchall()
    puzzles = conn.execute(
        "select count(*) as total from public.user_games ug"
        " join public.mistakes mi on mi.game_id = ug.game_id"
        " join public.moves m on m.id = mi.move_id and m.color = ug.color"
        " where ug.user_id = %s and mi.is_puzzle",
        (user_id,),
    ).fetchone()["total"]
    return {"total": total, "puzzles": puzzles, "games": games}
