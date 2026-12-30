import chess
import pytest
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb

from app import main, worker
from app.analysis.evaluation import win_from_cp
from app.features.calculate import finding, grading

from .conftest import USER_A, USER_B
from .test_clock import slow_game
from .test_evaluation import FakeEngine
from .test_puzzles import TODAY

# White's 3rd move of the game in test_clock: 3. Bc4 Nf6 4. d3
PLY = 5
LINE = ["f1c4", "g8f6", "d2d3"]


def top(move, win, *more):
    return {"move": move, "cp": 0, "mate": None, "win": win, "line": [move, *more]}


TOPS = [top("f1c4", 50, "g8f6"), top("f1b5", 47), top("a2a3", 30)]


@pytest.fixture
def client(conn):
    return TestClient(main.app)


@pytest.fixture
def position(conn):
    return add_hard(conn, slow_game(conn))


def add_hard(conn, game_id):
    move_id = conn.execute("select id from public.moves where game_id = %s and ply = %s",
                           (game_id, PLY)).fetchone()["id"]
    conn.execute("insert into public.hard_positions values (%s, 18, %s)", (move_id, Jsonb(TOPS)))
    return move_id


@pytest.fixture
def stockfish(monkeypatch):
    """`evals` has White's cp by the last move played, 0 for the rest."""
    class Fake:
        evals = {}
        replies = {}
        second = 0  # how far behind the second-best move is, in cp for the side to move

        async def check(self, board, depth, *_, seconds, count):
            self.asked.append(board.peek().uci())
            cp = self.evals.get(board.peek().uci(), 0)
            reply = self.replies.get(board.peek().uci()) or next(iter(board.legal_moves)).uci()
            behind = self.second * (-1 if board.turn == chess.WHITE else 1)
            lines = [
                {"move": reply, "cp": now, "mate": None, "win": win_from_cp(now), "line": [reply]}
                for now in (cp, cp + behind)
            ]
            return {"cp": cp, "mate": None, "win": win_from_cp(cp), "depth": depth,
                    "lines": lines[:count]}

    fake = Fake()
    fake.asked = []
    monkeypatch.setattr(main.live, "check", fake.check)
    return fake


def send(client, move_id, line=LINE, verdict="even", candidates=(), status=200):
    body = {"candidates": list(candidates), "line": line, "verdict": verdict, "seconds": 60}
    response = client.post(f"/api/calculate/{move_id}", json=body)
    assert response.status_code == status, response.text
    return response.json()


# --- What is hard ---


def depths(quick="a2a3", late="f1c4", others=(30, 30, 30), best=50, last=18):
    rest = [top(move, win) for move, win in zip(("b2b3", "c2c3", "d2d3"), others)]
    wrong = [top(quick, 45), *rest]
    right = [top(late, best), *rest]
    return {depth: wrong if depth < 10 else right for depth in range(1, last + 1)}


def test_a_move_a_quick_look_misses_is_hard():
    assert finding.is_hard(depths(), "g8f6")


@pytest.mark.parametrize("found, last", [
    (depths(quick="f1c4"), "g8f6"),              # seen at once
    (depths(others=(48, 47, 30)), "g8f6"),       # three right moves
    (depths(best=95), "g8f6"),                   # already won
    (depths(best=20, others=(5, 5, 5)), "g8f6"),  # already lost
    (depths(), "b5c4"),                          # takes back
    ({}, "g8f6"),
])
def test_what_is_not_hard(found, last):
    assert not finding.is_hard(found, last)


def test_searching_stops_early_only_when_it_is_clear():
    assert finding.hopeless(depths(others=(49, 49, 49)), 12)
    assert finding.hopeless(depths(quick="f1c4"), 12)
    assert not finding.hopeless(depths(), 12)


def test_the_worker_searches_every_game_once(conn, monkeypatch):
    game_id = slow_game(conn)
    conn.execute("update public.games set status = 'second'")
    conn.execute("update public.moves set win_before = 95 where ply = 17")
    # The sample game is short, so ask from the start.
    monkeypatch.setattr(finding, "CANDIDATES", finding.CANDIDATES.replace("16", "3"))
    seen = []
    monkeypatch.setattr(finding, "look", lambda engine, board, depth: seen.append(board.fen()) or depths())
    assert worker.find_hard_positions(conn, FakeEngine(), 18)
    assert not worker.find_hard_positions(conn, FakeEngine(), 18)
    assert seen and all(" w " in fen for fen in seen)  # only the user's own side
    rows = conn.execute("select h.*, m.game_id from public.hard_positions h"
                        " join public.moves m on m.id = h.move_id").fetchall()
    assert rows and {row["game_id"] for row in rows} == {game_id}
    assert rows[0]["top_moves"][0]["move"] == "f1c4"


def test_a_game_that_fails_is_not_tried_forever(conn, monkeypatch):
    slow_game(conn)
    conn.execute("update public.games set status = 'second'")

    def broken(*_):
        raise ValueError("no")

    monkeypatch.setattr(finding, "search", broken)
    assert worker.find_hard_positions(conn, FakeEngine(), 18)
    assert not worker.find_hard_positions(conn, FakeEngine(), 18)


def test_looking_reads_every_depth():
    board = chess.Board()
    # Every move is as good as the others here, so it gives up on the way.
    assert finding.look(FakeEngine(), board, 18) == {}
    found = finding.look(FakeEngine(), board, 11)
    assert list(found) == list(range(1, 12)) and len(found[1]) == finding.LINES


# --- The question ---


def test_the_question_gives_nothing_away(client, position):
    body = client.get("/api/calculate").json()
    assert set(body["position"]) == {
        "id", "white", "black", "white_rating", "black_rating", "time_class", "date_played",
        "color", "fen_before", "last_move"}
    assert (body["left"], body["tried"]) == (1, 0)
    assert client.get(f"/api/calculate/{position}").json() == body["position"]


def test_each_position_comes_once(client, position, stockfish):
    send(client, position)
    body = client.get("/api/calculate").json()
    assert body["position"] is None
    assert (body["left"], body["tried"], body["found"], body["held"]) == (0, 1, 1, 1)


def test_a_puzzle_already_tried_is_left_out(conn, client, position):
    conn.execute(
        "with mi as (insert into public.mistakes (game_id, move_id, top_moves)"
        " select game_id, id, '[]' from public.moves where id = %s returning id)"
        " insert into public.puzzle_progress (user_id, mistake_id, next_due)"
        " select %s, id, %s from mi", (position, USER_A, TODAY))
    assert client.get("/api/calculate").json()["position"] is None


def test_other_users_see_nothing(client, position, monkeypatch):
    monkeypatch.setenv("user_id", USER_B)
    assert client.get("/api/calculate").json()["position"] is None
    assert client.get(f"/api/calculate/{position}").status_code == 404
    send(client, position, status=404)


# --- Grading ---


def test_a_line_that_holds(client, position, stockfish):
    body = send(client, position, candidates=["f1b5"])
    result = body["result"]
    assert result["found"] and result["held"] and result["agrees"]
    assert result["broke"] is None and result["missed"] == [] and result["unfinished"] is None
    assert body["answer"]["san"] == "Bc4" and body["answer"]["top_moves"] == TOPS


def test_a_wrong_first_move(client, position, stockfish):
    result = send(client, position, ["a2a3", "g8f6"])["result"]
    assert not result["found"] and not result["held"] and not result["agrees"]
    assert result["broke"]["index"] == 0 and result["broke"]["mine"]
    assert result["broke"]["better"] == TOPS[0]["line"]
    assert stockfish.asked == ["a2a3"]  # the rest doesn't matter anymore
    assert [one["move"] for one in result["missed"]] == ["f1c4", "f1b5"]


def test_a_move_stockfish_did_not_list(client, position, stockfish):
    stockfish.evals = {"h2h3": 0, "h2h4": -300}
    assert send(client, position, ["h2h3"])["result"]["found"]
    assert not send(client, position, ["h2h4"])["result"]["found"]


def test_a_reply_that_is_too_kind(client, position, stockfish):
    stockfish.evals = {"g8f6": 200, "d2d3": 200}
    stockfish.replies = {"f1c4": "f8c5"}
    result = send(client, position)["result"]
    assert result["found"] and not result["held"]
    assert result["broke"]["index"] == 1 and not result["broke"]["mine"]
    assert result["broke"]["better"] == ["f8c5"]


def test_a_later_move_of_mine_that_fails(client, position, stockfish):
    stockfish.evals = {"d2d3": -200}
    result = send(client, position)["result"]
    assert (result["broke"]["index"], result["broke"]["mine"]) == (2, True)


def test_the_verdict(client, position, stockfish):
    assert not send(client, position, verdict="winning")["result"]["agrees"]
    assert grading.agrees("better", 54) and not grading.agrees("better", 52)
    assert [grading.verdict_for(win) for win in (100, 75, 74, 50, 30, 0)] == [
        "winning", "winning", "better", "even", "worse", "losing"]


def test_stopping_before_the_last_decision(client, position, stockfish):
    stockfish.second = -300
    assert send(client, position)["result"]["unfinished"]


def test_black_is_graded_from_blacks_side(conn, client, stockfish):
    game_id = slow_game(conn)
    conn.execute("update public.user_games set color = 'black'")
    move_id = conn.execute("select id from public.moves where game_id = %s and ply = 6",
                           (game_id,)).fetchone()["id"]
    conn.execute("insert into public.hard_positions values (%s, 18, %s)",
                 (move_id, Jsonb([top("g8f6", 50), top("a7a6", 30)])))
    stockfish.evals = {"g8f6": -300, "d2d3": -300}
    result = send(client, move_id, ["g8f6", "d2d3"], "better")["result"]
    # White's d3 kept what White had, so the line holds and Black is better.
    assert result["held"] and result["agrees"]


def test_only_the_first_try_is_saved(conn, client, position, stockfish):
    send(client, position, [], None)
    send(client, position)
    row = conn.execute("select * from public.calculations").fetchone()
    assert (row["line"], row["verdict"], row["found"], row["held"]) == ([], None, False, False)


def test_what_is_refused(conn, client, position, stockfish):
    send(client, position, ["f1c5"], status=422)
    send(client, position, LINE, None, status=422)
    send(client, position, [], "even", status=422)
    assert conn.execute("select count(*) as n from public.calculations").fetchone()["n"] == 0
