from datetime import datetime, timezone

import chess
import pytest
from fastapi.testclient import TestClient

from app import main
from app.analysis.evaluation import win_from_cp
from app.config import first_depth, second_depth
from app.features import clock, training
from app.shared import Step

from .conftest import USER_A, USER_B
from .test_evaluation import FakeEngine
from .test_puzzles import ids, progress
from .test_worker import BAD_MOVES, add_game, run_next

TODAY = datetime.now(timezone.utc).date()
DAY = {"today": str(TODAY), "zone": "UTC"}
PGN = "1. e4 e5 2. Nf3 Nc6 3. Bc4 Nf6 4. d3 Bc5 5. O-O d6 6. h3 h6 7. a3 a6 0-1"


def slow_game(conn, number=1, thinks=(5,), **changes):
    """A 3+2 game where White took 30 seconds for the moves at `thinks`, all of them fine."""
    game_id = add_game(conn, number, pgn=PGN)
    conn.execute(
        "update public.moves set win_before = 50, win_after = 50, win_lost = 0, cp_before = 0,"
        " cp_after = 0, label = 'good', best_move = 'a2a3', time_spent = 1 where game_id = %s",
        (game_id,))
    conn.execute(
        "update public.moves set time_spent = 30 where game_id = %s and ply = any(%s)",
        (game_id, list(thinks)))
    game = {"status": "first", "base_time": 180, "increment": 2, "time_class": "blitz"} | changes
    names = ", ".join(f"{name} = %({name})s" for name in game)
    conn.execute(f"update public.games set {names} where id = %(id)s", game | {"id": game_id})
    return game_id


@pytest.fixture
def client(conn):
    return TestClient(main.app)


@pytest.fixture
def stockfish(monkeypatch):
    class Fake:
        cp = 0

        async def check(self, board, depth, settled):
            self.depths.append(depth)
            win = win_from_cp(self.cp)
            return {"cp": self.cp, "mate": None, "win": win, "depth": depth, "lines": []}

    fake = Fake()
    fake.depths = []
    monkeypatch.setattr(main.live, "check", fake.check)
    return fake


def new_round(client):
    response = client.get("/api/clock", params=DAY)
    assert response.status_code == 200, response.text
    return response.json()


def choose(client, move_id, move, seconds=9, status=200):
    response = client.post(f"/api/clock/{move_id}", json={"move": move, "seconds": seconds})
    assert response.status_code == status, response.text
    return response.json()


def test_long_thinks_come_with_nothing_given_away(conn, client):
    slow_game(conn, thinks=(1, 5, 6))  # the first move has nothing before it, 6 is Black's
    found = new_round(client)
    assert (found["left"], found["size"], found["done_today"]) == (1, 10, 0)
    [position] = found["positions"]
    assert set(position) == set(clock.QUESTION)
    assert (position["seconds"], position["time_spent"]) == (15, 30)
    board = chess.Board(position["fen_earlier"])
    board.push_uci(position["last_move"])
    assert board.fen() == position["fen_before"]


@pytest.mark.parametrize("left_out", [
    "update public.moves set time_spent = 19.9 where ply = 5",
    "update public.moves set win_before = 95 where ply = 5",
    "update public.moves set time_spent = null",
    "update public.games set time_class = 'daily'",
    "update public.games set base_time = null",
    "update public.games set base_time = 30",
    "update public.games set status = 'pending'",
])
def test_what_is_left_out(conn, client, left_out):
    slow_game(conn)
    conn.execute(left_out)
    assert new_round(client)["positions"] == []


def test_how_it_turned_out_does_not_matter(conn, client):
    """Bad thinks and good ones both come up, or the comparison with the game is unfair."""
    slow_game(conn, thinks=(5, 7))
    conn.execute("update public.moves set label = 'blunder', win_after = 10 where ply = 7")
    assert new_round(client)["left"] == 2


def test_one_kind_of_game_at_a_time(conn, client):
    slow_game(conn, 1, thinks=(5, 7))
    slow_game(conn, 2, base_time=240)
    slow_game(conn, 3, base_time=60, time_class="bullet")
    positions = new_round(client)["positions"]
    assert {position["time_class"] for position in positions} == {"blitz"}
    assert sorted(position["seconds"] for position in positions) == [15, 15, 20]


def test_a_good_choice(conn, client, stockfish):
    slow_game(conn)
    [position] = new_round(client)["positions"]
    result = choose(client, position["id"], "d2d4")
    assert result["judgement"]["correct"] and not result["judgement"]["is_original"]
    assert result["answer"]["uci"] == "f1c4" and result["answer"]["best"]["move"] == "a2a3"
    # Pass 1 found this position's eval, so the choice is checked just as deep.
    assert stockfish.depths == [first_depth()]
    assert new_round(client)["left"] == 0


def test_a_bad_choice_and_the_first_one_counts(conn, client, stockfish):
    slow_game(conn)
    [position] = new_round(client)["positions"]
    stockfish.cp = -400
    result = choose(client, position["id"], "d2d4")["judgement"]
    assert (result["correct"], result["label"]) == (False, "blunder")
    choose(client, position["id"], "a2a3")
    assert client.get("/api/clock/so-far/blitz").json() == {
        "tried": 1, "good": 0, "good_in_game": 1}
    choose(client, position["id"], "e1e5", status=422)


def test_the_games_own_move_keeps_its_result(conn, client, stockfish):
    slow_game(conn, thinks=(5, 7))
    conn.execute("update public.moves set label = 'mistake', win_after = 38 where ply = 7")
    good, bad = (conn.execute("select id from public.moves where ply = %s", (ply,))
                 .fetchone()["id"] for ply in (5, 7))
    assert choose(client, good, "f1c4")["judgement"]["correct"]
    result = choose(client, bad, "d2d3")["judgement"]
    assert (result["correct"], result["label"], result["is_original"]) == (False, "mistake", True)
    assert stockfish.depths == []


def test_out_of_time(conn, client):
    slow_game(conn)
    [position] = new_round(client)["positions"]
    result = choose(client, position["id"], None, 15)
    assert result["judgement"] is None and result["answer"]["san"] == "Bc4"
    saved = conn.execute("select * from public.clock_tries").fetchone()
    assert (saved["move_tried"], saved["good"], saved["seconds"]) == (None, False, 15)


def test_the_puzzle_schedule_stays_the_same(conn, client, stockfish):
    add_game(conn)
    engine = FakeEngine(cp=0, scores=BAD_MOVES)
    run_next(conn, engine), run_next(conn, engine)
    conn.execute("update public.moves set time_spent = 30 where ply = 3")
    conn.execute("update public.moves set win_before = 50 where ply = 3")
    [position] = new_round(client)["positions"]
    choose(client, position["id"], None)
    assert all(progress(conn, puzzle_id) is None for puzzle_id in ids(conn))
    assert conn.execute("select count(*) as n from public.attempts").fetchone()["n"] == 0
    # A mistake was looked at deeper, so a choice there is too.
    choose(client, position["id"], "a2a4")
    assert stockfish.depths == [second_depth()]


def test_belongs_to_the_user(conn, client, monkeypatch):
    slow_game(conn)
    [position] = new_round(client)["positions"]
    monkeypatch.setenv("user_id", USER_B)
    assert new_round(client)["left"] == 0
    choose(client, position["id"], "a2a3", status=404)


# --- Today's session ---


def test_a_round_every_third_day(conn, client, monkeypatch):
    monkeypatch.setattr(clock, "SIZE", 2)
    monkeypatch.setattr(clock, "ROUND_DAYS", clock.ROUND_DAYS.replace(">= 10", ">= 2"))
    slow_game(conn, thinks=(3, 5, 7, 9, 11))
    moves = [row["id"] for row in conn.execute(
        "select id from public.moves where time_spent = 30 order by ply")]

    def step():
        found = client.get("/api/training", params=DAY).json()["steps"]
        return next((s["done"], s["total"]) for s in found if s["key"] == "clock")

    assert step() == (0, 2)
    clock.save(conn, USER_A, moves[0], None, False, 15)
    assert step() == (1, 2)
    clock.save(conn, USER_A, moves[1], None, False, 15)
    assert step() == (2, 2)
    assert client.get("/api/training", params=DAY).json()["streak"] == 1
    conn.execute("update public.clock_tries set tried_at = now() - interval '2 days'")
    assert step() == (0, 0)
    conn.execute("update public.clock_tries set tried_at = now() - interval '3 days'")
    assert step() == (0, 2)
    clock.save(conn, USER_A, moves[2], None, False, 15)
    clock.save(conn, USER_A, moves[3], None, False, 15)
    conn.execute("update public.clock_tries set tried_at = now() - interval '3 days'")
    assert step() == (0, 0)  # only one position left, too few for a round


def test_the_session_does_not_grow():
    def kept(**steps):
        found = training.fit([Step(key, *count) for key, count in steps.items()])
        return [step.key for step in found if step.total]

    assert kept(puzzles=(0, 8), playout=(0, 1), clock=(0, 10), review=(0, 1)) == [
        "puzzles", "playout"]
    assert kept(puzzles=(8, 8), playout=(0, 0), clock=(4, 10), review=(0, 1)) == [
        "puzzles", "clock"]
    assert kept(puzzles=(8, 8), playout=(0, 0), clock=(0, 0), review=(0, 1)) == [
        "puzzles", "review"]
    assert kept(playout=(1, 1), clock=(10, 10), review=(0, 1)) == ["playout", "clock"]
    assert kept(playout=(0, 1), clock=(0, 10), review=(1, 1)) == ["playout", "review"]
