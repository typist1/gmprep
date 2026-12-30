"""Asks Lichess's tablebase, one request at a time, and keeps every answer.

It's always right, but only for 7 pieces or fewer. Only positions are sent.
"""

import threading
import time

import chess
import requests
from psycopg.types.json import Jsonb

from ...db import connect
from ...sites.common import RATE_LIMIT_WAIT, USER_AGENT

URL = "https://tablebase.lichess.ovh/standard"
MOST_PIECES = 7
PAUSE = 1.0  # seconds between two requests

# The 50-move rule turns a "cursed" win into a draw. A "maybe" win only misses it if the
# counter is at its very worst, and here it always starts at 0.
RESULTS = {
    "win": "win", "syzygy-win": "win", "maybe-win": "win",
    "cursed-win": "draw", "draw": "draw", "blessed-loss": "draw",
    "maybe-loss": "loss", "syzygy-loss": "loss", "loss": "loss",
}
OTHER_SIDE = {"win": "loss", "draw": "draw", "loss": "win"}
WORTH = {"loss": 0, "draw": 1, "win": 2}


class Unavailable(Exception):
    """The message is shown to the user."""


def read(position: str, data: dict) -> dict:
    """What we keep of an answer: {"result", "moves": [{"uci", "result", "mate"}]}, all for the
    side to move, best move first. `mate` is how many plies until mate, if it's known.
    Without a result for everything, the result is None and there are no moves."""
    if "unknown" in (data["category"], *(move["category"] for move in data["moves"])):
        return {"result": None, "moves": []}
    legal = {move.uci() for move in chess.Board(f"{position} 0 1").legal_moves}
    moves = [
        {
            "uci": move["uci"],
            "result": OTHER_SIDE[RESULTS[move["category"]]],
            "mate": abs(move["dtm"]) if move["dtm"] is not None else None,
        }
        for move in data["moves"]
    ]
    if {move["uci"] for move in moves} != legal:
        raise ValueError("These aren't the moves of this position")
    return {"result": RESULTS[data["category"]], "moves": moves}


class Tablebase:
    """One request at a time for the whole app, and none for a while after Lichess says stop."""

    def __init__(self):
        self.lock = threading.Lock()
        self.not_before = 0.0
        self.limited_until = 0.0

    def ask(self, position: str) -> dict:
        with self.lock:
            if time.monotonic() < self.limited_until:
                raise Unavailable("Lichess asked us to slow down. Try again in a minute.")
            time.sleep(max(0.0, self.not_before - time.monotonic()))
            try:
                response = requests.get(
                    URL, params={"fen": f"{position} 0 1"},
                    headers={"User-Agent": USER_AGENT}, timeout=(5, 15),
                )
            except requests.RequestException:
                raise Unavailable(
                    "Could not reach Lichess's tablebase. Check your connection."
                ) from None
            finally:
                self.not_before = time.monotonic() + PAUSE
            if response.status_code == 429:
                self.limited_until = time.monotonic() + RATE_LIMIT_WAIT
                raise Unavailable("Lichess asked us to slow down. Try again in a minute.")
        if not response.ok:
            raise Unavailable(f"Lichess's tablebase returned an error ({response.status_code}).")
        try:
            return read(position, response.json())
        except (ValueError, KeyError, TypeError):
            raise Unavailable("Lichess answered with something we can't read.") from None


tablebase = Tablebase()


def look_up(position: str) -> dict:
    """No database connection stays open while Lichess is thinking."""
    with connect() as conn:
        kept = conn.execute(
            "select answer from public.tablebase_positions where position = %s", (position,)
        ).fetchone()
    if kept:
        return kept["answer"]
    answer = tablebase.ask(position)
    with connect() as conn:
        conn.execute(
            "insert into public.tablebase_positions (position, answer) values (%s, %s)"
            " on conflict do nothing",
            (position, Jsonb(answer)),
        )
    return answer


def keeping(answer: dict) -> list[dict]:
    """The moves that keep the result, best first."""
    return [move for move in answer["moves"] if move["result"] == answer["result"]]
