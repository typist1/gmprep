"""Analyzes saved games in the background. Run with: python -m app.worker"""

import logging
import signal
import time

import chess
import chess.engine
import psycopg

from . import jobs
from .analysis import analyze_game, examine_move, open_engine
from .config import ConfigError, first_depth, second_depth, stockfish_path
from .db import connect

IDLE_WAIT = 3
RECONNECT_WAIT = 10

log = logging.getLogger("worker")


def first_pass(conn: psycopg.Connection, engine, game: dict, depth: int) -> str:
    def save(rows: list[dict]) -> None:
        game["claimed_at"] = jobs.save_evals(conn, game["id"], game["claimed_at"], rows)

    moves = jobs.load_moves(conn, game["id"])
    accuracy = analyze_game(engine, moves, depth, save)
    jobs.finish_first_pass(
        conn, game["id"], game["claimed_at"], accuracy, engine.id["name"], depth
    )
    return f"{len(moves)} moves"


def second_pass(conn: psycopg.Connection, engine, game: dict, depth: int) -> str:
    colors = jobs.player_colors(conn, game["id"])
    played = [move["uci"] for move in jobs.load_moves(conn, game["id"])]
    todo = jobs.moves_to_examine(conn, game["id"], colors)
    if game["second_depth"] in (None, depth):
        # Rows already here came from this depth, so this is a game being continued.
        todo = [move for move in todo if not move["has_mistake"]]
    for move in todo:
        board = chess.Board()
        for uci in played[: move["ply"] - 1]:
            board.push_uci(uci)
        values, mistake = examine_move(engine, board, played[move["ply"] - 1], depth)
        game["claimed_at"] = jobs.save_examined(
            conn, game["id"], game["claimed_at"], move, values, mistake
        )
    jobs.finish_second_pass(
        conn, game["id"], game["claimed_at"], colors, engine.id["name"], depth
    )
    return f"{len(todo)} mistakes checked"


def process(conn: psycopg.Connection, engine, game: dict, depths: tuple[int, int]) -> None:
    """Runs the next pass on one claimed game. Problems with the game are saved on it.

    Both passes keep `game["claimed_at"]` up to date as they save.
    """
    started = time.monotonic()
    name = f"game {game['id']} ({game['white'] or 'Unknown'} vs {game['black'] or 'Unknown'})"
    try:
        if game["status"] == "pending":
            step, summary = 1, first_pass(conn, engine, game, depths[0])
        else:
            step, summary = 2, second_pass(conn, engine, game, depths[1])
        seconds = time.monotonic() - started
        log.info("Pass %d done for %s: %s in %.0fs", step, name, summary, seconds)
    except jobs.ClaimLost:
        log.warning("Another worker took over %s", name)
    except psycopg.OperationalError:
        raise  # the connection is gone, so this isn't the game's fault
    except KeyboardInterrupt:
        jobs.release(conn, game["id"], game["claimed_at"])  # saved moves are kept
        raise
    except Exception as error:
        log.exception("Could not analyze %s", name)
        jobs.mark_failed(conn, game["id"], game["claimed_at"], f"{type(error).__name__}: {error}")
        if isinstance(error, chess.engine.EngineTerminatedError):
            raise


def work(path: str, depths: tuple[int, int], stop_when_idle: bool = False) -> None:
    """Works through the queue with one engine and one connection."""
    with connect() as conn, open_engine(path) as engine:
        log.info("Ready: %s, depth %d then %d", engine.id["name"], *depths)
        waiting = False
        while True:
            game = jobs.claim_next(conn)
            if game:
                waiting = False
                process(conn, engine, game, depths)
            elif stop_when_idle:
                return
            else:
                if not waiting:
                    log.info("No games waiting")
                waiting = True
                time.sleep(IDLE_WAIT)


def _stop(*_) -> None:
    raise KeyboardInterrupt


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    for stop_signal in (signal.SIGINT, signal.SIGTERM):
        signal.signal(stop_signal, _stop)
    try:
        path, depths = stockfish_path(), (first_depth(), second_depth())
        while True:
            try:
                work(path, depths)
            except psycopg.OperationalError as error:
                log.warning("Database problem, retrying in %ds: %s", RECONNECT_WAIT, error)
                time.sleep(RECONNECT_WAIT)
            except chess.engine.EngineTerminatedError:
                log.warning("Stockfish stopped. Starting it again")
                time.sleep(1)
    except ConfigError as error:
        raise SystemExit(str(error)) from None
    except KeyboardInterrupt:
        log.info("Stopped. Unfinished games continue next time")


if __name__ == "__main__":
    main()
