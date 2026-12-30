"""Saves one game with its moves, or links the user to it if somebody already has it."""

from datetime import datetime
from uuid import UUID

from psycopg import Connection
from psycopg.types.json import Jsonb

from ...sites.parse import ParsedGame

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
