import asyncio
import shutil

import chess
import pytest
from fastapi.testclient import TestClient

from app import main
from app.analysis import jobs
from app.analysis.evaluation import judge
from app.analysis.live import LiveEngine
from app.features.importing import saving
from app.sites import chesscom

from . import samples
from .conftest import USER_A, USER_B
from .test_evaluation import FakeEngine, played
from .test_worker import BAD_MOVES, add_game, get, run_next

def test_judge():
    assert judge(60, 60) == (True, None)
    assert judge(60, 55) == (True, None)
    assert judge(60, 70) == (True, None)  # a deeper look can like it even more
    assert judge(60, 54.9) == (False, "inaccuracy")
    assert judge(60, 40) == (False, "blunder")


def test_trying_moves_at_a_mistake(conn, monkeypatch):
    game_id = add_game(conn)
    engine = FakeEngine(cp=0, scores=BAD_MOVES)
    run_next(conn, engine), run_next(conn, engine)
    client = TestClient(main.app)
    first, second = [
        top["move"] for top in client.get(f"/api/games/{game_id}").json()["moves"][0]["top_moves"]
    ]
    asked = []

    async def check(board, depth, settled):
        assert settled({"win": 20, "depth": 12}) and not settled({"win": 20, "depth": 11})
        assert not settled({"win": 45, "depth": 15})
        asked.append((board.peek().uci(), depth))
        win = {"d2d4": 48, "a2a3": 30}[board.peek().uci()]
        return {"depth": depth, "cp": -9, "mate": None, "win": win,
                "lines": [{"line": ["e7e5", "g1f3"]}]}

    monkeypatch.setattr(main.live, "check", check)

    def attempt(move, ply=1, status=200):
        response = client.post(f"/api/games/{game_id}/mistakes/{ply}/try", json={"move": move})
        assert response.status_code == status, response.text
        return response.json()

    best = attempt(first)
    assert best["correct"] and best["is_best"] and len(best["reply"]) == 5
    assert attempt(second)["correct"] and not attempt(second)["is_best"]
    original = attempt("f2f3")
    assert not original["correct"] and original["is_original"] and original["label"] == "blunder"
    assert asked == []  # all of those were already known

    assert attempt("d2d4")["correct"]
    worse = attempt("a2a3")
    assert (worse["correct"], worse["label"], worse["win"]) == (False, "blunder", 30)
    assert worse["reply"] == ["e7e5", "g1f3"] and asked[0] == ("d2d4", 18)

    attempt("e2e5", status=422)
    attempt("e2e4", ply=2, status=404)  # the opponent's move
    monkeypatch.setenv("user_id", USER_B)
    attempt(first, status=404)
    assert conn.execute("select count(*) as n from public.attempts").fetchone()["n"] == 0


needs_stockfish = pytest.mark.skipif(not shutil.which("stockfish"), reason="no Stockfish")


def test_game_shows_only_the_users_mistakes(conn, monkeypatch):
    game_id = add_game(conn)
    rival = chesscom.to_game(samples.chesscom(url="https://www.chess.com/game/live/1"), "rival")
    saving.save_game(conn, USER_B, rival, "black")
    engine = FakeEngine(cp=0, scores=BAD_MOVES)
    run_next(conn, engine), run_next(conn, engine)  # covers both sides

    client = TestClient(main.app)
    game = client.get(f"/api/games/{game_id}").json()
    assert all(move["phase"] == "opening" for move in game["moves"])
    assert game["color"] == "white" and [m["ply"] for m in game["moves"]] == [1, 2, 3, 4]
    assert [bool(m["top_moves"]) for m in game["moves"]] == [True, False, True, False]
    monkeypatch.setenv("user_id", USER_B)
    game = client.get(f"/api/games/{game_id}").json()
    assert [bool(m["top_moves"]) for m in game["moves"]] == [False, True, False, False]


def test_other_peoples_games_are_hidden(conn, monkeypatch):
    game_id = add_game(conn)
    monkeypatch.setenv("user_id", USER_B)
    client = TestClient(main.app)
    assert client.get(f"/api/games/{game_id}").status_code == 404
    client.post(f"/api/games/{game_id}/prioritize")
    assert get(conn, game_id)["priority"] == 0


def test_last_opened_game_goes_first(conn):
    ids = [add_game(conn, n, end_time=1_700_000_000 + n) for n in (1, 2, 3)]
    client = TestClient(main.app)
    for game_id in ids[:2]:
        assert client.post(f"/api/games/{game_id}/prioritize").status_code == 204
    assert [jobs.claim_next(conn)["id"] for _ in ids] == [ids[1], ids[0], ids[2]]


def test_says_if_the_worker_is_on_this_game(conn):
    first, second = add_game(conn, 1), add_game(conn, 2)
    client = TestClient(main.app)

    def shown(game_id):
        game = client.get(f"/api/games/{game_id}").json()
        return game["analyzing"], game["working"]

    assert shown(first) == (False, False)
    client.post(f"/api/games/{first}/prioritize")
    assert jobs.claim_next(conn)["id"] == first
    assert shown(first) == (True, True) and shown(second) == (False, True)
    # A worker that was stopped leaves its claim behind.
    conn.execute("update public.games set claimed_at = now() - interval '3 minutes'")
    assert shown(first) == (False, False)


@pytest.mark.parametrize("moves", [["e2e5"], ["0000"], ["e2e4", "e2e4"], ["hello"]])
def test_illegal_positions_are_rejected(moves):
    assert TestClient(main.app).post("/api/evaluate", json={"moves": moves}).status_code == 422


def test_checkmate_needs_no_engine():
    mate = ["f2f3", "e7e5", "g2g4", "d8h4"]
    response = TestClient(main.app).post("/api/evaluate", json={"moves": mate})
    assert response.json() == {"depth": 0, "cp": None, "mate": 0, "win": 0, "lines": []}


@needs_stockfish
def test_live_engine():
    async def scenario():
        live = LiveEngine()
        try:
            first = live.evaluate(chess.Board())
            started = await anext(first)
            assert started["depth"] == 1 and len(started["lines"]) == 2
            assert started["lines"][0]["line"][0] == started["lines"][0]["move"]

            # A new position takes over, and the old search ends by itself.
            async def rest():
                return [result async for result in first]

            old = asyncio.create_task(rest())
            await asyncio.sleep(0.1)
            queen_down = played("e2e4", "e7e5", "d1h5", "g8f6", "a2a3", "f6h5")
            async for result in live.evaluate(queen_down):
                if result["depth"] == 8:
                    break
            assert result["win"] < 20  # White's side, with White to move
            assert (await asyncio.wait_for(old, 5) or [started])[-1]["depth"] < 22

            # Only one legal move: still reports, with a single line.
            single = chess.Board("7k/8/8/8/8/8/5q2/7K w - - 0 1")
            single.remove_piece_at(chess.F2)
            single.set_piece_at(chess.G3, chess.Piece(chess.QUEEN, chess.BLACK))
            async for result in live.evaluate(single):
                assert len(result["lines"]) == min(2, single.legal_moves.count())
                break
        finally:
            await live.close()

    asyncio.run(asyncio.wait_for(scenario(), 30))


@needs_stockfish
def test_checking_one_move():
    async def scenario():
        live = LiveEngine()
        try:
            result = await live.check(played("e2e4", "e7e5", "d1h5", "g8f6"), 10)
            assert result["depth"] == 10 and len(result["lines"]) == 1
            assert (await live.check(played("f2f3", "e7e5", "g2g4", "d8h4"), 10))["mate"] == 0

            early = await live.check(played("e2e4"), 40, lambda now: now["depth"] >= 5)
            assert 5 <= early["depth"] < 40

            # A newer request takes over, so this one has no answer to give.
            slow = asyncio.create_task(live.check(chess.Board(), 40))
            await asyncio.sleep(0.3)
            assert (await live.check(played("e2e4"), 6))["depth"] == 6
            assert await asyncio.wait_for(slow, 5) is None
        finally:
            await live.close()

    asyncio.run(asyncio.wait_for(scenario(), 30))
