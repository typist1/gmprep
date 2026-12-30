"""Finds an opponent's bad opening moves with Stockfish. Runs in the worker, never the server.

What it finds is kept in their games as `bad`, once for each position and move, and a game
that is done has `checked`: `all` if every move of theirs was looked at, `repeats` if only the
ones they played more than once were, or `failed`. See docs/features/opponents.md.
"""

import time
from collections import Counter
from collections.abc import Iterator
from datetime import datetime

import chess
from psycopg import Connection
from psycopg.types.json import Jsonb

from ...analysis.engine import evaluate, examine_move, move_values
from ..repertoire.lines import after_move
from .prep import with_moves

SCAN = 60  # their newest games with each color, where every move is looked at
SCAN_DEPTH = 10  # enough to notice that something is off. Those get a deeper look
REPEATED = 5  # win % points a move has to lose. The same as for the user's repeated mistakes
ONCE = 10  # a move played once only counts as a mistake or blunder
SAVE_SECONDS = 5

NEXT = """
select id, name, fetched_at, games from public.opponents
where exists (select 1 from jsonb_array_elements(games) game where not game ? 'checked')
order by fetched_at desc limit 1
"""

# Getting their games again replaces them, and then these are out of date.
SAVE = "update public.opponents set games = %s where id = %s and fetched_at = %s returning id"


def next_to_check(conn: Connection) -> dict | None:
    return conn.execute(NEXT).fetchone()


def save(conn: Connection, opponent: int, fetched_at: datetime, games: list[dict]) -> bool:
    """False if they were removed or their games were replaced in the meantime."""
    return conn.execute(SAVE, (Jsonb(games), opponent, fetched_at)).fetchone() is not None


def run(conn: Connection, engine, opponent: dict, depths: tuple[int, int]) -> bool:
    """Checks all games that aren't yet, saving on the way. False if it had to stop."""
    games, saved = opponent["games"], time.monotonic()
    for _ in check(engine, games, depths):
        if time.monotonic() - saved >= SAVE_SECONDS:
            if not save(conn, opponent["id"], opponent["fetched_at"], games):
                return False
            saved = time.monotonic()
    return save(conn, opponent["id"], opponent["fetched_at"], games)


def give_up(conn: Connection, opponent: dict) -> None:
    """Keeps what was found, and marks the rest so it isn't tried forever."""
    for game in opponent["games"]:
        game.setdefault("checked", "failed")
    save(conn, opponent["id"], opponent["fetched_at"], opponent["games"])


def check(engine, games: list[dict], depths: tuple[int, int]) -> Iterator[int]:
    """Changes `games` in place, and yields after each one that is done."""
    read = with_moves(games)  # the same games in the same order, with their positions
    own = [
        {(move["position"], move["uci"]) for move in game["moves"] if move["color"] == game["color"]}
        for game in read
    ]
    times = Counter(pair for pairs in own for pair in pairs)
    known = {(row["position"], row["move"]): row for game in games for row in game.get("bad", [])}
    settled = {pair for pair, row in known.items() if times[pair] < 2 or row["depth"] >= depths[1]}
    evals: dict[tuple[str, int], object] = {}
    key, seen = object(), Counter()

    def look(position: str, depth: int):
        if (position, depth) not in evals:
            evals[position, depth] = evaluate(engine, _board(position), depth, key)
        return evals[position, depth]

    def judge(position: str, uci: str, repeated: bool) -> dict | None:
        depth, least = (depths[0], REPEATED) if repeated else (SCAN_DEPTH, ONCE)
        before, after = look(position, depth), look(after_move(position, uci), depth)
        if not _counts(move_values(before, after, position.split()[1] == "w"), least):
            return None
        deeper = depths[1] if repeated else depths[0]
        values, lines = examine_move(engine, _board(position), uci, deeper)
        return _row(position, uci, values, lines, deeper) if _counts(values, least) else None

    for game, pairs, shown in zip(games, own, read):
        seen[game["color"]] += 1
        if "checked" in game:
            continue
        scan = seen[game["color"]] <= SCAN
        for move in shown["moves"]:
            pair = move["position"], move["uci"]
            repeated = times[pair] > 1
            if pair not in pairs or pair in settled or not (scan or repeated):
                continue
            settled.add(pair)
            if pair in known:  # from when they had played it only once
                for other in games:
                    other["bad"] = [row for row in other.get("bad", []) if _pair(row) != pair]
            if row := judge(*pair, repeated):
                game.setdefault("bad", []).append(row)
        game["checked"] = "all" if scan else "repeats"
        yield sum("checked" in one for one in games)


def _board(position: str) -> chess.Board:
    return chess.Board(f"{position} 0 1")


def _pair(row: dict) -> tuple[str, str]:
    return row["position"], row["move"]


def _counts(values: dict, least: float) -> bool:
    """Bad enough, and the game wasn't decided before it or still won after it."""
    return values["win_lost"] >= least and values["win_before"] > 10 and values["win_after"] < 90


def _row(position: str, uci: str, values: dict, lines: dict, depth: int) -> dict:
    """`cp` and `mate` are from White's side, after the move."""
    return {
        "position": position,
        "move": uci,
        "label": values["label"],
        "lost": round(values["win_lost"], 1),
        "cp": values["cp_after"],
        "mate": values["mate_after"],
        "better": lines["top_moves"][0]["line"],
        "punish": lines["punishing_line"],
        "depth": depth,
    }


def keep_checks(old: list[dict], new: list[dict]) -> None:
    """Games that were checked before stay checked when they are fetched again. What was found
    in one that is gone moves to another game with the same move."""
    before = {game["url"]: game for game in old}
    for game in new:
        same = before.pop(game["url"], {})
        if same.get("checked", "failed") != "failed" and same["moves"] == game["moves"]:
            game["checked"] = same["checked"]
            if same.get("bad"):
                game["bad"] = same["bad"]
    left = {_pair(row): row for game in before.values() for row in game.get("bad", [])}
    if left:
        for game, read in zip(new, with_moves(new)):
            for move in read["moves"]:
                if row := left.pop((move["position"], move["uci"]), None):
                    game["bad"] = [*game.get("bad", []), row]
