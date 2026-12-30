from datetime import date, datetime, timedelta, timezone

import chess
import pytest
from fastapi.testclient import TestClient

from app import main
from app.analysis.engine import score_values
from app.features import playout

from .conftest import USER_A, USER_B
from .test_worker import add_game

TODAY = datetime.now(timezone.utc).date()
DAY = {"today": str(TODAY), "zone": "UTC"}
PGN = "1. e4 e5 2. Nf3 Nc6 3. Bc4 Nf6 4. d3 Bc5 5. O-O d6 6. h3 h6 7. a3 a6 0-1"
SHUFFLE = ["g1f3", "g8f6", "f3g1", "f6g8"]


def winning_game(conn, number=1, wins=(50, 60, 90, 91, 90, 40, 30), **changes):
    """A lost game where White had these chances before each move, and 20 after the last."""
    game_id = add_game(conn, number, pgn=PGN, **changes)
    for turn, (before, after) in enumerate(zip(wins, [*wins[1:], 20])):
        conn.execute(
            "update public.moves set win_before = %s, win_after = %s, cp_before = 500,"
            " best_move = 'a2a3' where game_id = %s and ply = %s",
            (before, after, game_id, 2 * turn + 1),
        )
    conn.execute("update public.games set status = 'first' where id = %s", (game_id,))
    return game_id


@pytest.fixture
def client(conn):
    return TestClient(main.app)


@pytest.fixture
def stockfish(monkeypatch):
    """Plays the first legal move and says what `cp` is, from White's side."""
    class Fake:
        cp = 600
        calls = 0
        busy = 0

        async def check(self, board, depth, seconds):
            self.calls += 1
            if self.busy:
                self.busy -= 1
                return None
            line = [next(iter(board.legal_moves)).uci()]
            win = score_values(self.cp, None, board.turn, chess.WHITE)
            return {"depth": 9, **win, "lines": [{"move": line[0], **win, "line": line}]}

    fake = Fake()
    monkeypatch.setattr(main.live, "check", fake.check)
    return fake


def waiting(client, skip=(), **day):
    response = client.get("/api/playout", params={"today": str(TODAY), "skip": list(skip)} | day)
    assert response.status_code == 200, response.text
    return response.json()


def ply_of(client):
    found = waiting(client)["exercise"]
    return found and found["ply"]


def send(client, exercise, played, wins=None, status=200, **extra):
    body = {
        "ply": exercise["ply"], "moves": exercise["moves_before"] + played,
        "wins": wins or [90] * (len(played) // 2 + 1), "today": str(TODAY),
    } | extra
    response = client.post(f"/api/playout/{exercise['game_id']}/move", json=body)
    assert response.status_code == status, response.text
    return response.json()


def saved(conn):
    return conn.execute("select ended, converted, moves from public.playouts order by id").fetchall()


# --- Which position ---


def test_the_last_calm_turn_before_it_slipped(conn, client):
    game_id = winning_game(conn)
    found = waiting(client)
    assert (found["total"], found["due"], found["fresh"]) == (1, 0, 1)
    exercise = found["exercise"]
    # Ply 9 was winning too, but the move played there threw it away.
    assert (exercise["game_id"], exercise["ply"], exercise["color"]) == (game_id, 7, "white")
    assert len(exercise["moves_before"]) == 6 and exercise["last_move"] == "g8f6"
    assert exercise["start"] == {"cp": 500, "mate": None, "win": 91}
    assert exercise["still_winning"] is False


@pytest.mark.parametrize("wins", [
    (50, 50, 90, 40, 30, 30, 30),  # gone right away, so it's one hard move
    (50, 50, 99, 99, 99, 40, 30),  # nothing left to practice
    (50, 60, 80, 84, 84, 60, 50),
])
def test_poor_exercises_are_left_out(conn, client, wins):
    winning_game(conn, wins=wins)
    assert waiting(client)["exercise"] is None


def test_not_in_the_middle_of_a_fight(conn, client):
    winning_game(conn)
    conn.execute("update public.moves set san = 'Nxe4' where ply = 6")
    assert ply_of(client) == 5
    conn.execute("update public.moves set san = 'Bb4+' where ply = 4")
    assert ply_of(client) is None


def test_only_games_that_were_not_won(conn, client):
    game_id = winning_game(conn)
    conn.execute("update public.games set result = 'draw'")
    assert waiting(client)["exercise"]["outcome"] == "draw"
    conn.execute("update public.games set result = 'white' where id = %s", (game_id,))
    assert waiting(client)["total"] == 0
    assert client.get(f"/api/playout/{game_id}").status_code == 404


def test_order_and_skipping(conn, client):
    old = winning_game(conn, 1, end_time=1_700_000_000)
    new = winning_game(conn, 2, end_time=1_710_000_000)
    due = winning_game(conn, 3, end_time=1_690_000_000)
    playout.record(conn, USER_A, due, 7, False, TODAY - timedelta(1))
    skip = []
    for game_id in (due, new, old):
        assert waiting(client, skip)["exercise"]["game_id"] == game_id
        skip.append(game_id)
    assert waiting(client, skip)["exercise"] is None


# --- Playing ---


def test_stockfish_answers_and_nothing_is_saved_yet(conn, client, stockfish):
    winning_game(conn)
    exercise = waiting(client)["exercise"]
    answer = send(client, exercise, ["d2d3"], [91])
    assert answer["reply"] and answer["over"] is None and answer["eval"]["cp"] == 600
    assert answer["label"] == "good" and saved(conn) == []
    send(client, exercise, ["d2d5"], status=422)
    send(client, exercise, ["d2d3", "a7a6"], status=422)  # the user's turn, not Stockfish's
    send(client, exercise, [], status=422)


def test_stockfish_is_taken_by_another_tab(conn, client, stockfish):
    winning_game(conn)
    exercise = waiting(client)["exercise"]
    stockfish.busy = 2
    assert send(client, exercise, ["d2d3"])["reply"]
    stockfish.busy = 3
    assert "Your move is still here" in send(client, exercise, ["d2d3"], status=409)["detail"]
    assert saved(conn) == []


def test_the_win_is_gone_after_two_moves(conn, client, stockfish):
    winning_game(conn)
    exercise = waiting(client)["exercise"]
    stockfish.cp = -50
    first = send(client, exercise, ["d2d3"], [91])
    assert first["over"] is None and first["label"] == "blunder"
    moves = ["d2d3", "a7a6", "h2h3"]
    over = send(client, exercise, moves, [91, first["eval"]["win"]])["over"]
    assert over == {"ended": "slipped", "converted": False, "next_due": str(TODAY + timedelta(1))}
    assert saved(conn) == [{"ended": "slipped", "converted": False, "moves": moves}]


def test_retrying_the_middle_is_not_saved(conn, client, stockfish):
    winning_game(conn)
    exercise = waiting(client)["exercise"]
    stockfish.cp = 5000
    over = send(client, exercise, ["d2d3"], [91, 99, 99], practice=True)["over"]
    assert over == {"ended": "stockfish resigned", "converted": True, "next_due": None}
    assert saved(conn) == [] and waiting(client)["fresh"] == 1


def test_ended_by_eval():
    ended = playout.ended_by_eval
    assert ended([90, 98, 98]) is None and ended([98, 98, 98]) is None  # 98 to start with
    assert ended([90, 98, 98, 98]) == "stockfish resigned"
    assert ended([90, 98, 90, 98, 98]) is None
    assert ended([90, 40]) is None and ended([90, 40, 60]) is None
    assert ended([90, 40, 50]) == "slipped"
    assert ended([90] * 40) is None and ended([90] * 41) == "held"
    assert ended([90] * 41 + [70]) is None  # goes on until it's clear


def play(moves, fen=chess.STARTING_FEN):
    board = chess.Board(fen)
    for uci in moves:
        board.push_uci(uci)
    return board


def test_ended_by_rule():
    ended = playout.ended_by_rule
    # Twice, with a move that would make it three: a draw could be claimed, but isn't.
    assert ended(play(SHUFFLE + SHUFFLE[:3])) is None
    assert ended(play(SHUFFLE * 2)) == "repetition"
    assert ended(play(["f2f3", "e7e5", "g2g4", "d8h4"])) == "checkmate"
    assert ended(chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")) == "stalemate"
    assert ended(chess.Board("7k/8/6K1/8/8/8/8/6N1 b - - 0 1")) == "material"
    assert ended(chess.Board("7k/8/6K1/8/8/8/8/R7 b - - 99 90")) is None
    assert ended(chess.Board("7k/8/6K1/8/8/8/8/R7 b - - 100 90")) == "fifty moves"


def test_repetition_counts_the_real_game(conn, client, stockfish, monkeypatch):
    """The starting position came up twice in the game before the user took over."""
    game_id = winning_game(conn)
    game = SHUFFLE + ["g1f3", "g8f6", "f3g1"]
    for ply, uci in enumerate(game, 1):
        conn.execute("update public.moves set uci = %s where game_id = %s and ply = %s",
                     (uci, game_id, ply))
    exercise = waiting(client)["exercise"]
    assert exercise["ply"] == 7
    stockfish.cp = 0
    real = stockfish.check

    async def goes_back(board, depth, seconds):
        found = await real(board, depth, seconds)
        found["lines"][0]["line"] = ["f6g8"]
        return found

    monkeypatch.setattr(main.live, "check", goes_back)
    answer = send(client, exercise, ["f3g1"], [91])
    assert answer["reply"] == "f6g8" and answer["over"]["ended"] == "repetition"


# --- The schedule ---


def test_schedule(conn, client):
    game_id, day = winning_game(conn), date(2026, 1, 1)
    rests = []
    for converted in (True, True, True, False, True):
        due = playout.record(conn, USER_A, game_id, 7, converted, day)
        rests.append((due - day).days)
        assert playout.record(conn, USER_A, game_id, 7, not converted, due - timedelta(1)) == due
        day = due
    assert rests == [7, 30, 30, 1, 7]


def test_a_new_analysis_keeps_the_position(conn, client, stockfish):
    winning_game(conn)
    exercise = waiting(client)["exercise"]
    body = {"ply": 7, "moves": exercise["moves_before"], "today": str(TODAY)}
    path = f"/api/playout/{exercise['game_id']}"
    assert client.post(f"{path}/resign", json=body).json()["converted"] is False
    conn.execute("update public.moves set win_after = 60 where ply = 7")
    assert client.get(path).json()["ply"] == 7
    assert waiting(client)["next_due"] == str(TODAY + timedelta(1))


def test_only_from_the_users_own_game(conn, client, monkeypatch):
    game_id = winning_game(conn)
    body = {"ply": 7, "moves": [], "today": str(TODAY)}
    assert client.post(f"/api/playout/{game_id}/resign", json=body).status_code == 422
    monkeypatch.setenv("user_id", USER_B)
    assert waiting(client)["total"] == 0
    assert client.get(f"/api/playout/{game_id}").status_code == 404
    assert client.post(f"/api/playout/{game_id}/resign", json=body).status_code == 404


# --- Today's session ---


def test_takes_the_place_of_the_lost_game(conn, client):
    game_id = winning_game(conn)
    conn.execute("update public.games set status = 'second'")

    def steps():
        found = client.get("/api/training", params=DAY).json()["steps"]
        return {s["key"]: (s["done"], s["total"]) for s in found if s["total"]}

    def played(days):
        conn.execute("delete from public.playouts")
        conn.execute(
            "insert into public.playouts (user_id, game_id, ply, moves, ended, converted, played_at)"
            " values (%s, %s, 7, '{}', 'resigned', false, now() - %s * interval '1 day')",
            (USER_A, game_id, days))

    assert steps() == {"playout": (0, 1)}
    played(0)
    assert steps() == {"playout": (1, 1)}
    assert client.get("/api/training", params=DAY).json()["streak"] == 1
    played(2)
    assert steps() == {"review": (0, 1)}
    played(3)
    assert steps() == {"playout": (0, 1)}
    client.post(f"/api/games/{game_id}/reviewed", json={"reviewed": True})
    assert steps() == {"playout": (0, 1), "review": (1, 1)}
