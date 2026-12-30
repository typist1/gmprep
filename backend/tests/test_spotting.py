import chess
import pytest
from fastapi.testclient import TestClient

from app import main
from app.analysis import motifs
from app.analysis.evaluation import win_from_cp
from app.features import spotting

from .conftest import USER_B
from .test_clock import slow_game
from .test_puzzles import TODAY

# White to move, nothing going on.
QUIET = "r5k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1"


@pytest.fixture
def client(conn):
    return TestClient(main.app)


@pytest.fixture
def stockfish(monkeypatch):
    """Answers every reply with `cp`, from White's side."""
    class Fake:
        cp = 0

        async def check(self, board, depth, settled):
            self.boards.append(board.fen())
            win = win_from_cp(self.cp)
            return {"cp": self.cp, "mate": None, "win": win, "depth": depth, "lines": []}

    fake = Fake()
    fake.boards = []
    monkeypatch.setattr(main.live, "check", fake.check)
    return fake


def make_unsafe(conn, game_id, ply):
    """Turns a move of White into a blunder. The tactic itself comes from `tactics`."""
    move = conn.execute(
        "update public.moves set label = 'blunder', win_after = 20, win_lost = 30, cp_after = -376"
        " where game_id = %s and ply = %s returning id", (game_id, ply)).fetchone()["id"]
    reply = conn.execute("select uci from public.moves where game_id = %s and ply = %s",
                         (game_id, ply + 1)).fetchone()["uci"]
    return conn.execute(
        "insert into public.mistakes (game_id, move_id, top_moves, punishing_line)"
        " values (%s, %s, '[]', %s) returning move_id, id",
        (game_id, move, f'["{reply}"]')).fetchone()


@pytest.fixture
def tactics(monkeypatch):
    """Every mistake with a saved line allowed a fork. test_motifs.py has the real rules."""
    fork = {"kind": "fork", "san": "Nf3+", "later": 0, "pieces": ["king", "queen"]}

    def fake(fen, uci, top_moves, line, earlier):
        return {"missed": None, "allowed": fork if line else None}

    monkeypatch.setattr(motifs, "tactics", fake)
    return fork


@pytest.fixture
def games(conn, tactics):
    """Six games with one unsafe move each. The other moves from move 6 on are fine."""
    found = [make_unsafe(conn, slow_game(conn, number), 5) for number in range(6)]
    conn.execute("update public.moves set phase = 'opening'")
    conn.execute("update public.moves set best_move = 'g7g6' where color = 'black'")
    return found


def new_round(client):
    response = client.get("/api/spot")
    assert response.status_code == 200, response.text
    return response.json()["positions"]


def answer(client, move_id, reply, status=200):
    response = client.post(f"/api/spot/{move_id}", json={"reply": reply})
    assert response.status_code == status, response.text
    return response.json()


def fine_move(conn):
    return conn.execute(
        "select id from public.moves where ply = 13 order by id limit 1").fetchone()["id"]


# --- Which moves are asked ---


def test_a_round_is_mixed_and_gives_nothing_away(conn, client, games):
    unsafe = {row["move_id"] for row in games}
    for _ in range(5):
        found = new_round(client)
        assert len({one["id"] for one in found}) == spotting.SIZE
        assert sum(one["id"] in unsafe for one in found) in spotting.UNSAFE
        assert all(set(one) == set(spotting.QUESTION) for one in found)


def test_too_few_unsafe_moves_make_no_round(conn, client, games):
    answer(client, games[0]["move_id"], None)
    assert new_round(client) == []


@pytest.mark.parametrize("left_out", [
    "update public.moves set win_lost = 9 where label = 'blunder'",
    "update public.moves set win_before = 19 where label = 'blunder'",
    "update public.mistakes set punishing_line = '[]'",
    "update public.games set status = 'pending'",
])
def test_unsafe_moves_left_out(conn, client, games, left_out):
    conn.execute(left_out)
    assert new_round(client) == []


def test_a_tried_puzzle_is_left_out(conn, client, games):
    conn.execute(
        "insert into public.puzzle_progress (user_id, mistake_id, next_due, interval_days, streak)"
        " select user_id, %s, %s, 1, 0 from public.user_games limit 1", (games[0]["id"], TODAY))
    assert new_round(client) == []


def test_what_counts_as_safe():
    def safe(fen, uci, cp):
        white = spotting.is_safe(fen, uci, "white", cp)
        mirrored = uci[0] + str(9 - int(uci[1])) + uci[2] + str(9 - int(uci[3]))
        assert white == spotting.is_safe(chess.Board(fen).mirror().fen(), mirrored, "black", -cp)
        return white

    assert safe(QUIET, "a1b1", 0)
    # The rooks are even and the eval isn't, so something is still going to be lost.
    assert not safe(QUIET, "a1b1", -300)
    # The same when the piece that moved is the one that gets lost.
    assert not safe(QUIET, "a1a7", -500)
    # Halfway through trading rooks White is only ahead until Black takes back.
    trade = "rr4k1/5ppp/8/8/8/8/5PPP/RR4K1 w - - 0 1"
    assert safe(trade, "a1a8", 0)
    assert not safe(trade, "a1a8", -500)


def test_safe_moves_look_like_the_unsafe_ones():
    """A safe move that allows a check is chosen next to an unsafe one that does."""
    def move(uci, **more):
        return {"fen_before": QUIET, "uci": uci, "color": "white", "cp_after": 0, "win_before": 50,
                "phase": "endgame"} | more

    unsafe = move("a1b1")  # leaves a1, so Ra1 is a check
    alike, pawn, trade = move("a1c1"), move("h2h3"), move("a1a8")
    assert spotting.difference(unsafe, alike) < spotting.difference(unsafe, pawn)
    assert spotting.difference(unsafe, alike) < spotting.difference(unsafe, trade)
    assert spotting.difference(unsafe, alike) < spotting.difference(
        unsafe, move("a1c1", win_before=85))


# --- Answers ---


def test_the_punishing_reply_is_known(conn, client, games, stockfish, tactics):
    result = answer(client, games[0]["move_id"], "g8f6")
    assert result["unsafe"] and result["found"] and result["tactic"] == tactics
    assert result["line"] == ["g8f6"] and result["judgement"]["is_best"]
    assert stockfish.boards == []


def test_another_reply_counts_if_it_hurts(conn, client, games, stockfish):
    stockfish.cp = -150  # weaker than the best one, but still a mistake
    result = answer(client, games[0]["move_id"], "a7a6")
    assert result["found"] and not result["judgement"]["correct"]
    # Checked in the position after the move, with the opponent to play.
    assert stockfish.boards[0].split()[1] == "w"
    stockfish.cp = 0
    result = answer(client, games[1]["move_id"], "a7a6")
    assert result["unsafe"] and not result["found"]


def test_safe_moves_and_false_alarms(conn, client, games, stockfish):
    move_id = fine_move(conn)
    result = answer(client, move_id, None)
    assert (result["unsafe"], result["judgement"], result["line"]) == (False, None, [])
    result = answer(client, move_id, "b7b5")
    assert not result["unsafe"] and not result["found"]


def test_the_user_can_see_more_than_the_first_check(conn, client, games, stockfish):
    stockfish.cp = -400
    result = answer(client, fine_move(conn), "b7b5")
    assert result["unsafe"] and result["found"] and result["tactic"] is None


def test_the_first_answer_counts_and_puzzles_stay_the_same(conn, client, games, stockfish):
    first, second, third = (row["move_id"] for row in games[:3])
    answer(client, first, None), answer(client, first, "g8f6")
    answer(client, second, "g8f6")
    answer(client, third, "a7a6")
    answer(client, fine_move(conn), None)
    assert client.get("/api/spot/so-far").json() == {
        "unsafe": 3, "found": 1, "felt": 1, "safe": 1, "trusted": 1}
    for table in ("attempts", "puzzle_progress"):
        assert conn.execute(f"select count(*) as n from public.{table}").fetchone()["n"] == 0


def test_bad_requests(conn, client, games, monkeypatch):
    answer(client, games[0]["move_id"], "e1e8", status=422)
    # A bad move without a tactic has no clear answer.
    conn.execute("update public.mistakes set punishing_line = '[]' where id = %s",
                 (games[1]["id"],))
    answer(client, games[1]["move_id"], None, status=404)
    monkeypatch.setenv("user_id", USER_B)
    answer(client, games[0]["move_id"], None, status=404)
    assert new_round(client) == []
    assert client.get("/api/spot/so-far").json()["unsafe"] == 0
