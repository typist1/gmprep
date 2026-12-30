import asyncio
import json
from datetime import timedelta

import chess
import chess.engine
import pytest
from fastapi.testclient import TestClient

from app import main
from app.features import puzzles
from app.features.puzzles import lines

from .conftest import USER_A
from .test_evaluation import FakeEngine
from .test_puzzles import TODAY, attempt, ids, progress
from .test_worker import BAD_MOVES, add_game, run_next


def tops(*wins, moves=("e2e4", "d2d4")):
    return [{"move": move, "win": win, "line": [move]} for move, win in zip(moves, wins)]


START = ("g1f3", "g8f6")


@pytest.mark.parametrize("wins, asked", [
    ((60, 50), True), ((60, 51), False), ((99, 90), False), ((100, 100), False),
    ((25, 5), False), ((90,), False),
])
def test_only_a_real_decision_is_asked(wins, asked):
    assert lines.worth_asking(lines.board_after(START), tops(*wins)) is asked


def test_taking_back_is_not_asked():
    traded = lines.board_after(["e2e4", "d7d5", "b1c3", "d5e4"])
    assert not lines.worth_asking(traded, tops(80, 40, moves=("c3e4", "d2d4")))
    assert lines.worth_asking(traded, tops(80, 40, moves=("d2d4", "c3e4")))
    assert traded.peek().uci() == "d5e4"  # the board is left as it was
    # A quiet reply that gets taken isn't a trade.
    hanging = lines.board_after(["e2e4", "d7d5"])
    assert lines.worth_asking(hanging, tops(80, 40, moves=("e4d5", "d2d4")))


@pytest.mark.parametrize("depth, wins, done", [
    (11, (60, 60), False), (12, (60, 56), True), (12, (60, 55), False), (12, (20, 50), True),
])
def test_when_a_search_can_stop(depth, wins, done):
    assert lines.settled({"depth": depth, "lines": tops(*wins)}) is done


@pytest.fixture
def client(conn):
    add_game(conn)
    engine = FakeEngine(cp=0, scores=BAD_MOVES)
    run_next(conn, engine), run_next(conn, engine)
    return TestClient(main.app)


@pytest.fixture
def stockfish(monkeypatch):
    """Likes the first legal move much better than any other, for the first `rounds`
    positions with two lines. Single moves are bad for White."""
    class Fake:
        rounds, failing, searched = 9, False, 0

        async def check(self, board, depth, settled=None, seconds=10, count=1):
            if self.failing:
                raise chess.engine.EngineError("broken")
            if count == 1:
                line = [next(iter(board.legal_moves)).uci()] * 3
                return {"cp": -900, "mate": None, "win": 4, "depth": depth,
                        "lines": [{"move": line[0], "line": line}]}
            self.searched += 1
            wins = (50, 20) if self.searched <= self.rounds else (50, 48)
            found = []
            for move, win in zip(board.legal_moves, wins):
                after = board.copy()
                after.push(move)
                reply = next(iter(after.legal_moves)).uci()
                found.append({"move": move.uci(), "cp": 0, "mate": None, "win": win,
                              "line": [move.uci(), reply]})
            return {"depth": depth, "lines": found}

    fake = Fake()
    monkeypatch.setattr(main.live, "check", fake.check)
    monkeypatch.setattr(lines, "_found", {})
    return fake


def first_line(conn, puzzle_id):
    return puzzles.load(conn, USER_A, puzzle_id)["top_moves"][0]["line"]


def best_after(line):
    """What the fake Stockfish likes in a puzzle that starts at move 1."""
    return next(iter(lines.board_after(line).legal_moves)).uci()


def tries(conn):
    rows = conn.execute("select line, move_tried, correct from public.attempts order by id")
    return [tuple(row.values()) for row in rows]


def test_the_whole_line_makes_one_right_answer(conn, client, stockfish):
    puzzle_id = ids(conn)[0]
    move, reply = first_line(conn, puzzle_id)[:2]
    line, saved = [], []
    for _ in range(lines.MOVES - 1):
        result = attempt(client, puzzle_id, move, line=line)
        assert set(result) == {"reply"}  # nothing about the moves to come
        assert progress(conn, puzzle_id) is None  # still open, so leaving brings it back
        saved.append((line, move, True))
        line = [*line, move, result["reply"]]
        move = best_after(line)
    assert line[1] == reply
    solved = attempt(client, puzzle_id, move, line=line)
    assert solved["reply"] is None and solved["answer"]["moves_before"] == []
    assert solved["next_due"] == str(TODAY + timedelta(3))
    assert progress(conn, puzzle_id)["streak"] == 1
    assert tries(conn) == [*saved, (line, move, True)]
    assert stockfish.searched == lines.MOVES - 1  # each position is searched once


def test_a_wrong_second_move_is_a_miss(conn, client, stockfish):
    stockfish.rounds = 1
    puzzle_id = ids(conn)[0]
    move = first_line(conn, puzzle_id)[0]
    line = [move, attempt(client, puzzle_id, move)["reply"]]
    best = best_after(line)
    wrong = attempt(client, puzzle_id, "b2b4", line=line)
    assert not wrong["judgement"]["correct"] and wrong["answer"] is None
    assert not wrong["judgement"]["is_original"] and best not in json.dumps(wrong)
    assert wrong["next_due"] == str(TODAY + timedelta(1))
    solved = attempt(client, puzzle_id, best, line=line)
    assert solved["answer"] and solved["next_due"] == wrong["next_due"]
    assert progress(conn, puzzle_id)["streak"] == 0


def test_hint_and_answer_in_the_middle(conn, client, stockfish):
    first, second = ids(conn)
    move = first_line(conn, first)[0]
    line = [move, attempt(client, first, move)["reply"]]
    body = {"today": str(TODAY), "line": line}
    hint = client.post(f"/api/puzzles/{first}/hint", json=body).json()
    assert hint == {"square": best_after(line)[:2], "next_due": str(TODAY + timedelta(1))}
    shown = client.post(f"/api/puzzles/{first}/reveal", json=body).json()
    assert shown["next_move"]["move"] == best_after(line) and shown["answer"]["game_id"]
    at_start = client.post(f"/api/puzzles/{second}/reveal", json={"today": str(TODAY)}).json()
    assert at_start["next_move"] is None


def test_a_right_move_counts_without_stockfish(conn, client, stockfish):
    stockfish.failing = True
    puzzle_id = ids(conn)[0]
    move, reply = first_line(conn, puzzle_id)[:2]
    assert attempt(client, puzzle_id, move)["answer"]
    # Later in the line there's nothing saved to judge with, so nothing is counted.
    attempt(client, puzzle_id, "b2b4", status=503, line=[move, reply])
    assert len(tries(conn)) == 1


def test_impossible_lines_are_refused(conn, client, stockfish):
    puzzle_id = ids(conn)[0]
    for line in (["e2e4"], ["e2e5", "e7e5"], ["f2f3", "e7e5", "g2g4", "d8h4"], ["e2e4"] * 6):
        attempt(client, puzzle_id, "a2a3", status=422, line=line)
    assert tries(conn) == []


def test_black_to_move_sees_its_own_side(stockfish):
    """`win` comes from White's side, and best_two turns it around."""
    found = asyncio.run(lines.best_two(["e2e4"]))
    assert [top["win"] for top in found] == [50, 80]
