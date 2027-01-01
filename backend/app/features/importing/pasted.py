"""Games from a pasted PGN."""

from collections import Counter
from datetime import datetime, timezone
from uuid import UUID

from psycopg import Connection

from ...sites import chesscom
from ...sites.parse import SkipGame, parse_pasted, split_pgn
from .accounts import list_accounts
from .saving import save_game


def _known(name: str | None) -> str | None:
    return None if name in (None, "", "?") else name


def preview(conn: Connection, user_id: UUID, text: str) -> list[dict]:
    """The games in a text, each with the color the user probably played."""
    mine = {(account["site"], account["username"]) for account in list_accounts(conn, user_id)}
    games = []
    for pasted in split_pgn(text):
        game = pasted.game
        suggested = None
        if game:
            sides = [
                color
                for color in ("white", "black")
                if (game.source, (getattr(game, color) or "").lower()) in mine
            ]
            suggested = sides[0] if len(sides) == 1 else None
        games.append(
            {
                "pgn": pasted.pgn,
                "white": game.white if game else _known(pasted.headers.get("White")),
                "black": game.black if game else _known(pasted.headers.get("Black")),
                "date_played": game.date_played if game else None,
                "result": game.result if game else None,
                "ply_count": game.ply_count if game else None,
                "error": pasted.error,
                "suggested_color": suggested,
                "no_clocks": bool(game) and game.time_class != "daily"
                and all(move["clock_seconds"] is None for move in game.moves),
            }
        )
    return games


def import_pasted(conn: Connection, user_id: UUID, games: list[tuple[str, str]]) -> dict:
    """`games` has the PGN of each one and the color the user played."""
    saved = already_had = 0
    skipped: Counter[str] = Counter()
    lookups: dict = {}
    started = datetime.now(timezone.utc)
    for pgn, color in games:
        try:
            game = parse_pasted(pgn)
        except SkipGame as reason:
            skipped[str(reason)] += 1
            continue
        if game.source == "chess.com":
            game.url = chesscom.resolve_uuid_link(game, lookups)
        if save_game(conn, user_id, game, color, imported_at=started):
            saved += 1
        else:
            already_had += 1
    return {"saved": saved, "already_had": already_had, "skipped": skipped}
