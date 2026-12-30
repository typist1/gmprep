import json
from collections.abc import Iterator
from datetime import datetime, timezone

import requests

from .common import Filters, ImportFailed, Notice, PlayerFound, Skipped, request
from .parse import ParsedGame, SkipGame, build_moves, check_playable, read_single, side_of

API = "https://lichess.org/api/games/user"
EARLIEST = 1356998400070  # the oldest timestamp Lichess accepts

SPEEDS = {"ultraBullet": "bullet", "correspondence": "daily"}
PERF_TYPES = {
    "bullet": "ultraBullet,bullet",
    "blitz": "blitz",
    "rapid": "rapid",
    "classical": "classical",
    "daily": "correspondence",
}
UNFINISHED = {"created", "started", "aborted", "noStart", "unknownFinish"}
ENDINGS = {
    "mate": "checkmate",
    "resign": "resigned",
    "outoftime": "timeout",
    "timeout": "abandoned",  # Lichess's word for a player who left
    "stalemate": "stalemate",
    "draw": "draw",
    "cheat": "rules infraction",
    "insufficientMaterialClaim": "insufficient material",
}


def _name(player: dict) -> str | None:
    if "user" in player:
        return player["user"]["name"]
    if "aiLevel" in player:
        return f"Stockfish level {player['aiLevel']}"
    return player.get("name")


def to_game(data: dict, username: str) -> ParsedGame:
    if data["variant"] == "fromPosition":
        raise SkipGame("custom position")
    if data["variant"] != "standard":
        raise SkipGame("variant")
    if data["status"] in UNFINISHED:
        raise SkipGame("unfinished")
    if not data.get("moves"):
        raise SkipGame("no moves")

    game = read_single(data["pgn"])
    check_playable(game)
    clock = data.get("clock") or {}
    base, increment = clock.get("initial"), clock.get("increment")
    clocks = [centis / 100 for centis in data["clocks"]] if data.get("clocks") else None
    moves, board = build_moves(game, base, increment, clocks, use_clocks=bool(clock))
    white, black = data["players"]["white"], data["players"]["black"]
    opening = data.get("opening") or {}
    return ParsedGame(
        source="lichess",
        url=f"https://lichess.org/{data['id']}",
        white=_name(white),
        black=_name(black),
        white_rating=white.get("rating"),
        black_rating=black.get("rating"),
        result=data.get("winner", "draw"),
        ended=ENDINGS.get(data["status"]),
        date_played=datetime.fromtimestamp(data["lastMoveAt"] / 1000, timezone.utc),
        base_time=base,
        increment=increment,
        time_class=SPEEDS.get(data["speed"], data["speed"]),
        rated=data["rated"],
        opening_code=opening.get("eco"),
        opening_name=opening.get("name"),
        pgn=data["pgn"],
        final_fen=board.fen(),
        moves=moves,
        color=side_of(
            username, white.get("user", {}).get("id"), black.get("user", {}).get("id")
        ),
    )


def raw_games(username: str, params: dict) -> Iterator[PlayerFound | Notice | dict]:
    """Games as Lichess sends them, newest first, read from one long response.

    Raises RequestException or ValueError if the connection drops on the way."""
    response = yield from request(
        "Lichess",
        f"{API}/{username}",
        params=params,
        headers={"Accept": "application/x-ndjson"},
        stream=True,
    )
    with response:
        yield PlayerFound()
        for line in response.iter_lines():
            if line:
                yield json.loads(line)


def fetch_games(
    username: str, filters: Filters
) -> Iterator[PlayerFound | Notice | Skipped | ParsedGame]:
    """Newest first."""
    params = {
        "perfType": ",".join(PERF_TYPES[name] for name in sorted(filters.time_classes)),
        "pgnInJson": "true",
        "clocks": "true",
        "opening": "true",
    }
    if filters.since:
        params["since"] = max(EARLIEST, int(filters.since.timestamp() * 1000))
    if filters.until:
        params["until"] = max(EARLIEST, int(filters.until.timestamp() * 1000) - 1)

    matched = 0
    try:
        for data in raw_games(username, params):
            if not isinstance(data, dict):
                yield data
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
    except (requests.RequestException, ValueError):
        raise ImportFailed("The connection to Lichess dropped. Import again to continue.") from None
