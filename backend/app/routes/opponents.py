"""Opponent prep. The logic is in `app/features/opponents/`."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException
from psycopg import Connection
from pydantic import BaseModel

from ..config import current_user_id
from ..db import connect
from ..features.openings import load_games
from ..features.opponents import fetching
from ..features.opponents.players import look_up
from ..features.opponents.prep import report
from ..features.repertoire.lines import load
from ..shared import Color, TimeClass
from ..sites.common import ImportFailed, check_username
from ..store import OUTCOME

router = APIRouter()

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


class Player(BaseModel):
    site: Literal["chess.com", "lichess"]
    username: str


def _username(name: str) -> str:
    try:
        return check_username(name)
    except ImportFailed as error:
        raise HTTPException(422, str(error)) from None


def _everyone(conn: Connection) -> list[dict]:
    return conn.execute(
        f"select {ABOUT}, {COUNTS} from public.opponents"
        " where user_id = %s order by fetched_at desc, id desc",
        (current_user_id(),),
    ).fetchall()


@router.get("/api/opponents")
def list_opponents():
    """`fetching` are the ones whose games are on their way. `checked` counts the games that
    the worker is done with."""
    # Read first: one that is done in between then shows twice for a moment, instead of never.
    on_their_way = fetching.of(current_user_id())
    with connect() as conn:
        return {"opponents": _everyone(conn), "fetching": on_their_way}


@router.get("/api/players")
def find_players(username: str):
    """Who has this username on each site."""
    return look_up(_username(username))


@router.post("/api/opponents", status_code=202)
def fetch_opponent(body: Player):
    """Starts getting a player's games, for the first time or again."""
    fetching.start(current_user_id(), body.site, _username(body.username))


@router.post("/api/opponents/fetching/{fetching_id}/forget", status_code=204)
def forget_fetching(fetching_id: int):
    fetching.forget(current_user_id(), fetching_id)


@router.get("/api/opponents/{opponent_id}")
def prepare(
    opponent_id: int, color: Color, time_class: TimeClass | None = None, since: date | None = None
):
    with connect() as conn:
        user_id = current_user_id()
        row = conn.execute(
            f"select {ABOUT}, games from public.opponents where user_id = %s and id = %s",
            (user_id, opponent_id),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "That opponent isn't saved anymore.")
        games = row.pop("games")
        own, saved = load_games(conn, user_id, color), load(conn, user_id)
        met = conn.execute(MET, (user_id, row["site"], row["username"])).fetchall()
    return {
        "opponent": {
            **row, "games": len(games), "checked": sum("checked" in game for game in games)
        },
        "met": met,
        **report(games, own, saved, color, time_class, since),
    }


@router.post("/api/opponents/{opponent_id}/remove", status_code=204)
def remove_opponent(opponent_id: int):
    with connect() as conn:
        conn.execute(
            "delete from public.opponents where user_id = %s and id = %s",
            (current_user_id(), opponent_id),
        )
