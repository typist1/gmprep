"""The opponents the user saved."""

from datetime import date
from uuid import UUID

from psycopg import Connection

from ...errors import NotFound
from ..games import OUTCOME
from ..openings import load_games
from ..repertoire.lines import load as load_moves
from .prep import report

ABOUT = "id, site, username, name, fetched_at"

# Only ones from the same site: another site's player with that name can be anyone.
MET = f"""
select g.id, ug.color, {OUTCOME} as outcome, g.time_class, g.date_played, g.opening_name
from public.user_games ug join public.games g on g.id = ug.game_id
where ug.user_id = %s and g.source = %s
  and lower(case ug.color when 'white' then g.black else g.white end) = %s
order by g.date_played desc nulls last, g.id desc
"""

COUNTS = """jsonb_array_length(games) as games,
  (select count(*)::int from jsonb_array_elements(games) game where game ? 'checked') as checked"""


def everyone(conn: Connection, user_id: UUID) -> list[dict]:
    """`checked` counts the games that the worker is done with."""
    return conn.execute(
        f"select {ABOUT}, {COUNTS} from public.opponents"
        " where user_id = %s order by fetched_at desc, id desc",
        (user_id,),
    ).fetchall()


def load(conn: Connection, user_id: UUID, opponent_id: int, color: str) -> dict:
    """Everything prepare() needs, so no connection stays open while it works."""
    row = conn.execute(
        f"select {ABOUT}, games from public.opponents where user_id = %s and id = %s",
        (user_id, opponent_id),
    ).fetchone()
    if row is None:
        raise NotFound("That opponent isn't saved anymore.")
    return {
        "games": row.pop("games"),
        "about": row,
        "own": load_games(conn, user_id, color),
        "saved": load_moves(conn, user_id),
        "met": conn.execute(MET, (user_id, row["site"], row["username"])).fetchall(),
    }


def prepare(found: dict, color: str, time_class: str | None, since: date | None) -> dict:
    games = found["games"]
    return {
        "opponent": {
            **found["about"],
            "games": len(games),
            "checked": sum("checked" in game for game in games),
        },
        "met": found["met"],
        **report(games, found["own"], found["saved"], color, time_class, since),
    }


def remove(conn: Connection, user_id: UUID, opponent_id: int) -> None:
    conn.execute(
        "delete from public.opponents where user_id = %s and id = %s", (user_id, opponent_id)
    )
