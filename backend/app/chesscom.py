import re
import threading
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone

from .parse import (
    ParsedGame,
    SkipGame,
    build_moves,
    check_playable,
    opening_from_eco_url,
    parse_time_control,
    read_single,
    side_of,
)
from .sites import Filters, ImportFailed, Notice, PlayerFound, Skipped, request

API = "https://api.chess.com/pub/player"
UUID_LINK = re.compile(r"/game/(?:live|daily)/([0-9a-f]{8}-[0-9a-f-]{27})$")

# Chess.com rate-limits parallel requests, so only one runs at a time.
_one_at_a_time = threading.Lock()

ENDINGS = {
    "checkmated": "checkmate",
    "resigned": "resigned",
    "timeout": "timeout",
    "abandoned": "abandoned",
    "stalemate": "stalemate",
    "repetition": "repetition",
    "agreed": "agreement",
    "insufficient": "insufficient material",
    "50move": "50-move rule",
    "timevsinsufficient": "timeout vs insufficient material",
}


def _get_json(url: str):
    with _one_at_a_time:
        response = yield from request("Chess.com", url)
    try:
        return response.json()
    except ValueError:
        raise ImportFailed("Chess.com sent a response we couldn't read.") from None


def to_game(data: dict, username: str) -> ParsedGame:
    if data.get("rules") != "chess":
        raise SkipGame("variant")
    if not data.get("pgn"):
        raise SkipGame("no moves")
    white, black = data["white"], data["black"]
    if white["result"] == "win":
        result, code = "white", black["result"]
    elif black["result"] == "win":
        result, code = "black", white["result"]
    else:
        result, code = "draw", white["result"]

    game = read_single(data["pgn"])
    check_playable(game)
    base, increment, daily = parse_time_control(data.get("time_control"))
    moves, board = build_moves(game, base, increment, use_clocks=not daily)
    eco = game.headers.get("ECO", "")
    return ParsedGame(
        source="chess.com",
        url=data["url"],
        white=white.get("username"),
        black=black.get("username"),
        white_rating=white.get("rating"),
        black_rating=black.get("rating"),
        result=result,
        ended=ENDINGS.get(code),
        date_played=datetime.fromtimestamp(data["end_time"], timezone.utc),
        base_time=base,
        increment=increment,
        time_class=data.get("time_class"),
        rated=data.get("rated"),
        opening_code=eco if eco not in ("", "?") else None,
        opening_name=opening_from_eco_url(data.get("eco") or game.headers.get("ECOUrl")),
        pgn=data["pgn"],
        final_fen=board.fen(),
        moves=moves,
        color=side_of(username, white.get("username"), black.get("username")),
    )


def raw_games(
    username: str, since: datetime | None = None, until: datetime | None = None
) -> Iterator[PlayerFound | Notice | dict]:
    """Games as Chess.com sends them, newest first. Asks for a month only when it's needed."""
    archives = (yield from _get_json(f"{API}/{username}/games/archives")).get("archives", [])
    yield PlayerFound()

    months = sorted((url[-7:] for url in archives if re.search(r"/\d{4}/\d\d$", url)), reverse=True)
    # A day of slack, because their months may not start at midnight UTC.
    day = timedelta(days=1)
    if since:
        first = (since.astimezone(timezone.utc) - day).strftime("%Y/%m")
        months = [month for month in months if month >= first]
    if until:
        last = (until.astimezone(timezone.utc) + day).strftime("%Y/%m")
        months = [month for month in months if month <= last]

    for month in months:
        games = (yield from _get_json(f"{API}/{username}/games/{month}")).get("games", [])
        for data in sorted(games, key=lambda item: item["end_time"], reverse=True):
            ended_at = datetime.fromtimestamp(data["end_time"], timezone.utc)
            if since and ended_at < since:
                continue
            if until and ended_at >= until:
                continue
            yield data


def fetch_games(
    username: str, filters: Filters
) -> Iterator[PlayerFound | Notice | Skipped | ParsedGame]:
    """Newest first, one month at a time."""
    matched = 0
    for data in raw_games(username, filters.since, filters.until):
        if not isinstance(data, dict):
            yield data
            continue
        if data.get("time_class") not in filters.time_classes:
            continue
        try:
            game = to_game(data, username)
        except SkipGame as reason:
            yield Skipped(str(reason))
            continue
        yield game
        matched += 1
        if filters.count and matched >= filters.count:
            return


def resolve_uuid_link(game: ParsedGame, cache: dict) -> str | None:
    """PGNs from the API link to a UUID, but the game's real url uses a number.

    Finds the real url so a pasted game matches the same game imported by username.
    """
    match = UUID_LINK.search(game.url or "")
    player = (game.white or "").lower()
    if not match or not game.date_played or not re.fullmatch(r"[a-z0-9_-]{2,30}", player):
        return game.url
    key = (player, game.date_played.strftime("%Y/%m"))
    if key not in cache:
        cache[key] = {}
        try:
            lookup = _get_json(f"{API}/{player}/games/{key[1]}")
            while True:
                next(lookup)  # rate limit notices have nowhere to go here
        except StopIteration as finished:
            cache[key] = {g.get("uuid"): g["url"] for g in finished.value.get("games", [])}
        except ImportFailed:
            pass
    return cache[key].get(match[1], game.url)
