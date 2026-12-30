"""Stockfish analysis. No database here.

Pass 1 evaluates every position of a game once. Pass 2 looks deeper at one bad move.
"""

from collections.abc import Callable
from dataclasses import dataclass

import chess
import chess.engine

from .evaluation import accuracy_win, game_accuracy, label_for, move_phases, white_win

LINE_PLIES = 6  # 3 moves per side
ENGINE_OPTIONS = {"Threads": 1, "Hash": 128}


@dataclass
class Evaluation:
    cp: int | None  # from White's side, like mate
    mate: int | None
    best_move: str | None


def open_engine(path: str) -> chess.engine.SimpleEngine:
    engine = chess.engine.SimpleEngine.popen_uci(path, setpgrp=True)  # Ctrl-C must not reach Stockfish
    engine.configure(ENGINE_OPTIONS)
    return engine


def evaluate(engine, board: chess.Board, depth: int, game: object) -> Evaluation:
    if board.is_checkmate():
        return Evaluation(None, 0, None)
    if board.is_stalemate():
        return Evaluation(0, None, None)
    info = engine.analyse(board, chess.engine.Limit(depth=depth), game=game)
    score = info["score"].white()
    line = info.get("pv")
    return Evaluation(score.score(), score.mate(), line[0].uci() if line else None)


def move_values(before: Evaluation, after: Evaluation, white_moved: bool) -> dict:
    """The columns of `moves` that pass 1 fills in, except phase."""
    win_before = white_win(before.cp, before.mate, white_moved)
    win_after = white_win(after.cp, after.mate, not white_moved)
    if not white_moved:
        win_before, win_after = 100 - win_before, 100 - win_after
    win_lost = max(0.0, win_before - win_after)
    return {
        "cp_before": before.cp,
        "mate_before": before.mate,
        "cp_after": after.cp,
        "mate_after": after.mate,
        "best_move": before.best_move,
        "win_before": win_before,
        "win_after": win_after,
        "win_lost": win_lost,
        "label": label_for(win_lost),
    }


def analyze_game(
    engine,
    moves: list[dict],
    depth: int,
    save: Callable[[list[dict]], None],
    batch_size: int = 20,
) -> tuple[float | None, float | None]:
    """`moves` are the saved rows in order. Continues from the first one with no eval.

    Calls `save` with small groups of finished moves. Returns both sides' accuracy.
    """

    #builds all the boards first
    board = chess.Board()
    boards = [board.copy()]
    for move in moves:
        board.push_uci(move["uci"])
        boards.append(board.copy())
    phases = move_phases(boards)

    done = 0
    while done < len(moves) and (
        #Find where to continue if the game was partly analyzed (e.g. connection dropped)
        moves[done]["cp_after"] is not None or moves[done]["mate_after"] is not None
    ):
        done += 1

    evals = [
        Evaluation(move["cp_before"], move["mate_before"], None) for move in moves[: min(done, 1)]
    ] + [Evaluation(move["cp_after"], move["mate_after"], None) for move in moves[:done]]

    if done < len(moves):
        game_key = object()  # tells the engine these positions are one game
        fresh = evaluate(engine, boards[done], depth, game_key)
        if done:
            # Keep the saved eval of this position. Only its best move was missing.
            evals[done].best_move = fresh.best_move
        else:
            evals.append(fresh)
        batch = []
        for index in range(done, len(moves)):
            evals.append(evaluate(engine, boards[index + 1], depth, game_key))
            values = move_values(evals[index], evals[index + 1], index % 2 == 0)
            batch.append({"id": moves[index]["id"], "phase": phases[index], **values})
            if len(batch) == batch_size:
                save(batch)
                batch = []
        if batch:
            save(batch)

    wins = [accuracy_win(e.cp, e.mate, index % 2 == 0) for index, e in enumerate(evals)]
    return game_accuracy(wins)


# --- Pass 2 ---


def score_values(
    cp: int | None, mate: int | None, turn: chess.Color, side: chess.Color
) -> dict:
    """An eval from White's side, plus the win % from the given side."""
    win = white_win(cp, mate, turn == chess.WHITE)
    return {"cp": cp, "mate": mate, "win": round(win if side == chess.WHITE else 100 - win, 2)}


def _scored(info: dict, board: chess.Board, side: chess.Color) -> dict:
    score = info["score"].white()
    return score_values(score.score(), score.mate(), board.turn, side)


def line_from(info: dict, board: chess.Board, side: chess.Color) -> dict:
    """One engine line as we store and send it, with moves as UCI."""
    line = [move.uci() for move in info["pv"][:LINE_PLIES]]
    return {"move": line[0], **_scored(info, board, side), "line": line}


def _search(
    engine, board: chess.Board, depth: int, count: int, game: object, mover: chess.Color
) -> tuple[list[dict], dict[str, dict]]:
    """The best `count` moves with their lines, and the best move's eval at each depth."""
    by_depth = {}
    limit = chess.engine.Limit(depth=depth)
    with engine.analysis(board, limit, multipv=count, game=game) as search:
        for info in search:
            exact = "score" in info and "lowerbound" not in info and "upperbound" not in info
            if exact and "depth" in info and info.get("multipv", 1) == 1:
                by_depth[str(info["depth"])] = _scored(info, board, mover)
        found = [info for info in search.multipv if info.get("pv") and "score" in info]
    lines = [line_from(info, board, mover) for info in found]
    return lines, by_depth


def is_puzzle(values: dict) -> bool:
    return (
        values["label"] in ("mistake", "blunder")
        and values["win_before"] > 10
        and values["win_after"] < 90
    )


def examine_move(engine, board: chess.Board, played: str, depth: int) -> tuple[dict, dict]:
    """Looks deeper at a move played on `board`.

    Returns the new values for `moves` and the values for `mistakes`.
    """
    mover = board.turn
    game = object()
    top_moves, before_depths = _search(engine, board, depth, 2, game, mover)
    if not top_moves:
        raise ValueError("Stockfish returned no moves")

    after_board = board.copy()
    after_board.push_uci(played)
    punishing_line, after_depths = [], {}
    if after_board.is_game_over():
        after = evaluate(engine, after_board, depth, game)
    else:
        replies, after_depths = _search(engine, after_board, depth, 1, game, mover)
        if not replies:
            raise ValueError("Stockfish returned no moves")
        after = Evaluation(replies[0]["cp"], replies[0]["mate"], None)
        punishing_line = replies[0]["line"]

    best = top_moves[0]
    before = Evaluation(best["cp"], best["mate"], best["move"])
    if played == best["move"]:
        # Nothing better existed. Two searches can still disagree a little, and that
        # must not turn the best move into a mistake whose answer is itself.
        before = Evaluation(after.cp, after.mate, played)
    values = move_values(before, after, mover == chess.WHITE)
    return values, {
        "punishing_line": punishing_line,
        "top_moves": top_moves,
        "eval_by_depth": {"before": before_depths, "after": after_depths},
        "is_puzzle": is_puzzle(values),
    }
