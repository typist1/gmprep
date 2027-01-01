"""Saves one game with its moves, or links the user to it if it's already there."""

import re
from datetime import datetime
from uuid import UUID

from psycopg import Connection
from psycopg.types.json import Jsonb

from ...sites.parse import SURE_LINK, ParsedGame

GAME_COLUMNS = (
    "source url white black white_rating black_rating result ended date_played base_time "
    "increment time_class rated opening_code opening_name ply_count pgn final_fen"
).split()

# The same game under another link, or without one: the same players, moves and result within
# two days (a pasted game often has only the day). Never two games that both have a sure link:
# the same players can play the same moves twice.
SAME = """
select g.id from public.user_games ug join public.games g on g.id = ug.game_id
where ug.user_id = %(user_id)s and ug.color = %(color)s
  and lower(g.white) = lower(%(white)s::text) and lower(g.black) = lower(%(black)s::text)
  and g.result = %(result)s and g.ply_count = %(ply_count)s and g.final_fen = %(final_fen)s
  and g.date_played between %(date_played)s::timestamptz - interval '2 days'
    and %(date_played)s::timestamptz + interval '2 days'
  and not (%(sure)s and coalesce(g.url, '') ~ %(sure_link)s)
order by g.id limit 1
"""

# One statement, so it is one transaction and one round trip to the database.
INSERT_GAME = f"""
with same as ({SAME}), new_game as (
  insert into public.games ({", ".join(GAME_COLUMNS)})
  select {", ".join(f"%({name})s" for name in GAME_COLUMNS)}
  where not exists (select 1 from same)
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

# `pasted` until somebody gets the game by username.
EXISTING = f"""
select g.id, g.status, g.ply_count, g.final_fen, not exists (
    select 1 from public.user_games ug where ug.game_id = g.id and ug.account_id is not null
  ) as pasted
from public.games g
where g.id = coalesce(({SAME}), (select id from public.games where url = %(url)s))
for update
"""

FILL_CLOCKS = """
update public.moves m set clock_seconds = v.clock_seconds, time_spent = v.time_spent
from jsonb_to_recordset(%(moves)s) as v(ply int, clock_seconds real, time_spent real)
where m.game_id = %(id)s and m.ply = v.ply and m.clock_seconds is null
"""


def saved_urls(conn: Connection, user_id: UUID) -> set[str]:
    """Games that don't have to be looked at again. Pasted ones aren't in it: the site's copy
    can have what they lack."""
    rows = conn.execute(
        "select g.url from public.games g join public.user_games ug on ug.game_id = g.id"
        " where ug.user_id = %s and g.url is not null and ug.account_id is not null",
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
    values = _values(user_id, game, color, account_id, imported_at)
    if conn.execute(INSERT_GAME, values).fetchone():
        return True
    return _link_existing(conn, values)


def save_games(
    conn: Connection,
    user_id: UUID,
    games: list[ParsedGame],
    account_id: int,
    imported_at: datetime,
) -> int:
    """Saves games of the user's account in one trip to the database, which is far away.
    Returns how many are new to them."""
    if not games:
        return 0
    rows = [_values(user_id, game, game.color, account_id, imported_at) for game in games]
    new = []
    with conn.cursor() as cursor:
        cursor.executemany(INSERT_GAME, rows, returning=True)
        for _ in rows:
            new.append(cursor.fetchone() is not None)
            cursor.nextset()
    return sum(is_new or _link_existing(conn, row) for is_new, row in zip(new, rows))


def _values(
    user_id: UUID, game: ParsedGame, color: str, account_id: int | None,
    imported_at: datetime | None,
) -> dict:
    values = {name: getattr(game, name) for name in GAME_COLUMNS}
    return values | {
        "user_id": user_id,
        "account_id": account_id,
        "color": color,
        "imported_at": imported_at,
        "moves": Jsonb(game.moves),
        "sure": bool(re.match(SURE_LINK, game.url or "")),
        "sure_link": SURE_LINK,
    }


def _has_same_pgn(conn: Connection, user_id: UUID, pgn: str) -> bool:
    row = conn.execute(
        "select 1 from public.games g join public.user_games ug on ug.game_id = g.id"
        " where ug.user_id = %s and g.url is null and g.pgn = %s limit 1",
        (user_id, pgn),
    ).fetchone()
    return row is not None


def _link_existing(conn: Connection, values: dict) -> bool:
    with conn.transaction():
        # The lock stops two users joining the same game from missing each other.
        game = conn.execute(EXISTING, values).fetchone()
        values = {**values, "id": game["id"]}
        if game["pasted"]:
            _complete(conn, game, values)
        side_covered = conn.execute(
            "select 1 from public.user_games where game_id = %(id)s and color = %(color)s limit 1",
            values,
        ).fetchone()
        added = conn.execute(
            "insert into public.user_games (user_id, game_id, account_id, color, imported_at)"
            " values (%(user_id)s, %(id)s, %(account_id)s, %(color)s,"
            "   coalesce(%(imported_at)s, now()))"
            " on conflict do nothing returning game_id",
            values,
        ).fetchone()
        if not added and values["account_id"]:
            conn.execute(
                "update public.user_games set account_id = %(account_id)s"
                " where user_id = %(user_id)s and game_id = %(id)s and account_id is null",
                values,
            )
        if added and not side_covered and game["status"] == "second":
            # Pass 2 hasn't covered this side yet, so let it run again.
            conn.execute(
                "update public.games set status = 'first' where id = %(id)s", values
            )
    return added is not None


def _complete(conn: Connection, game: dict, values: dict) -> None:
    """Adds what a pasted game lacks, like its clocks and opening. The site's own copy also
    replaces what the PGN said. The moves stay, and so does everything that belongs to them."""
    if any(game[name] != values[name] for name in ("ply_count", "final_fen")):
        return  # the same link, but the pasted moves were changed
    from_site = values["account_id"] is not None
    # Another row can have the link already, from another user.
    free = "case when exists (select 1 from public.games where url = %(url)s) then url else %(url)s end"
    changes = ["url = " + (free if from_site else f"coalesce(url, {free})")]
    for name in GAME_COLUMNS:
        if name not in ("url", "source", "ply_count", "final_fen"):
            order = f"%({name})s, {name}" if from_site else f"{name}, %({name})s"
            changes.append(f"{name} = coalesce({order})")
    if from_site:
        changes.append("source = %(source)s")
    conn.execute(f"update public.games set {', '.join(changes)} where id = %(id)s", values)
    conn.execute(FILL_CLOCKS, values)
