"""Analyzes saved games in the background. Run with: python -m app.worker"""

import logging
import multiprocessing
import signal
import time

import chess
import chess.engine
import psycopg

from .analysis import jobs
from .analysis.engine import analyze_game, examine_move, open_engine
from .config import ConfigError, first_depth, second_depth, stockfish_path, worker_count
from .db import connect
from .features.calculate import finding
from .features.opponents import check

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


def check_opponent(conn: psycopg.Connection, engine, depths: tuple[int, int]) -> bool:
    """Looks for the bad opening moves of a player the user prepares for. False if there is
    nobody left to check."""
    opponent = check.next_to_check(conn)
    if opponent is None:
        return False
    started = time.monotonic()
    try:
        finished = check.run(conn, engine, opponent, depths)
    except psycopg.OperationalError:
        raise
    except Exception as error:
        log.exception("Could not check the openings of %s", opponent["name"])
        check.give_up(conn, opponent)
        if isinstance(error, chess.engine.EngineTerminatedError):
            raise
        return True
    if finished:
        log.info("Checked the openings of %s in %.0fs", opponent["name"], time.monotonic() - started)
    else:
        log.info("The games of %s changed, so their check starts over", opponent["name"])
    return True


def find_hard_positions(conn: psycopg.Connection, engine, depth: int) -> bool:
    """Searches one game for positions to calculate. False if every game was searched."""
    side = finding.next_to_search(conn)
    if side is None:
        return False
    started = time.monotonic()
    try:
        count = finding.search(conn, engine, side, depth)
    except psycopg.OperationalError:
        raise
    except Exception as error:
        log.exception("Could not look for hard positions in game %d", side["game_id"])
        finding.mark_searched(conn, side)
        if isinstance(error, chess.engine.EngineTerminatedError):
            raise
        return True
    seconds = time.monotonic() - started
    log.info("Hard positions in game %d: %d in %.0fs", side["game_id"], count, seconds)
    return True


def work(
    path: str, depths: tuple[int, int], stop_when_idle: bool = False, first: bool = True
) -> None:
    """Works through the queue with one engine and one connection. An opponent goes before the
    user's own games, since a match won't wait. Hard positions are only looked for when no game
    waits. Only the first worker does either, since nothing claims them."""
    with connect() as conn, open_engine(path) as engine:
        log.info("Ready: %s, depth %d then %d", engine.id["name"], *depths)
        waiting = False
        while True:
            if first and check_opponent(conn, engine, depths):
                waiting = False
                continue
            game = jobs.claim_next(conn)
            if game:
                waiting = False
                process(conn, engine, game, depths)
            elif first and find_hard_positions(conn, engine, depths[1]):
                waiting = False
            elif stop_when_idle:
                return
            else:
                if not waiting:
                    log.info("No games waiting")
                waiting = True
                time.sleep(IDLE_WAIT)


def _stop(*_) -> None:
    # Ctrl-C can arrive twice, straight from the terminal and from the parent process.
    # The second one must not interrupt the cleanup. Not SIG_IGN: Python prints an error
    # if a signal is already on its way when that is set.
    _on_stop(lambda *_: None)
    raise KeyboardInterrupt


def _on_stop(handler) -> None:
    for stop_signal in (signal.SIGINT, signal.SIGTERM):
        signal.signal(stop_signal, handler)


def _start_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")


def run(path: str, depths: tuple[int, int], first: bool = True) -> None:
    """One worker process. Starts again after database and engine problems."""
    _on_stop(_stop)
    _start_logging()
    try:
        while True:
            try:
                work(path, depths, first=first)
            except psycopg.OperationalError as error:
                log.warning("Database problem, retrying in %ds: %s", RECONNECT_WAIT, error)
                time.sleep(RECONNECT_WAIT)
            except chess.engine.EngineTerminatedError:
                log.warning("Stockfish stopped. Starting it again")
                time.sleep(1)
    except ConfigError as error:
        raise SystemExit(str(error)) from None
    except KeyboardInterrupt:
        pass


def main() -> None:
    """Runs several workers at once. Claims keep them from sharing a game."""
    _start_logging()
    try:
        path, depths, count = stockfish_path(), (first_depth(), second_depth()), worker_count()
    except ConfigError as error:
        raise SystemExit(str(error)) from None
    # Only the first one checks opponents and looks for hard positions: nothing keeps two
    # from taking the same one.
    workers = [
        multiprocessing.Process(target=run, args=(path, depths, number == 0))
        for number in range(count)
    ]
    _on_stop(_stop)
    try:
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()
    except KeyboardInterrupt:
        for worker in workers:
            if worker.pid:
                worker.terminate()
        for worker in workers:
            if worker.pid:
                worker.join()
        log.info("Stopped. Unfinished games continue next time")


if __name__ == "__main__":
    main()
