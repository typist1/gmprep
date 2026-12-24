import json

import psycopg
import pytest
from fastapi.testclient import TestClient

from app import chesscom, main, store
from app.sites import PlayerFound, Skipped

from . import samples
from .conftest import USER_A, USER_B

def count(conn, table):
    return conn.execute(f"select count(*) as n from public.{table}").fetchone()["n"]


def test_saving_twice_adds_nothing(conn):
    game = chesscom.to_game(samples.chesscom(), "me")
    assert store.save_game(conn, USER_A, game, "white") is True
    assert store.save_game(conn, USER_A, game, "white") is False
    assert (count(conn, "games"), count(conn, "user_games"), count(conn, "moves")) == (1, 1, 4)
    row = conn.execute("select * from public.moves where ply = 3").fetchone()
    assert (row["uci"], row["clock_seconds"], row["time_spent"]) == ("g2g4", 50, 12)


def test_failed_move_leaves_no_game(conn):
    game = chesscom.to_game(samples.chesscom(), "me")
    game.moves[2]["color"] = "black"  # breaks the ply/color check
    with pytest.raises(psycopg.errors.CheckViolation):
        store.save_game(conn, USER_A, game, "white")
    assert (count(conn, "games"), count(conn, "user_games"), count(conn, "moves")) == (0, 0, 0)


@pytest.mark.parametrize(
    ("status", "color", "expected"),
    [("second", "black", "first"), ("second", "white", "second"), ("pending", "black", "pending")],
)
def test_second_user_shares_game(conn, status, color, expected):
    game = chesscom.to_game(samples.chesscom(), "me")
    store.save_game(conn, USER_A, game, "white")
    conn.execute("update public.games set status = %s", (status,))
    assert store.save_game(conn, USER_B, game, color) is True
    assert (count(conn, "games"), count(conn, "user_games"), count(conn, "moves")) == (1, 2, 4)
    assert conn.execute("select status from public.games").fetchone()["status"] == expected


def test_users_only_see_their_games(conn):
    store.save_game(conn, USER_A, chesscom.to_game(samples.chesscom(), "me"), "white")
    assert store.list_games(conn, USER_A, 50, 0)["total"] == 1
    assert store.list_games(conn, USER_B, 50, 0) == {
        "all_games": 0, "total": 0, "time_classes": [], "games": [],
    }


def test_game_filters(conn, monkeypatch):
    def add(number, color, winner, time_class, user=USER_A):
        data = samples.chesscom(
            url=f"https://www.chess.com/game/live/{number}", time_class=time_class,
            end_time=1_700_000_000 + number,
        )
        game = chesscom.to_game(data, "me")
        game.result = winner
        store.save_game(conn, user, game, color)

    add(1, "white", "white", "blitz")  # won
    add(2, "black", "white", "blitz")  # lost
    add(3, "black", "black", "rapid")  # won
    add(4, "white", "draw", "rapid")
    add(5, "white", "white", "bullet", USER_B)
    conn.execute("update public.moves set label = 'inaccuracy' where color = 'white'")
    client = TestClient(main.app)

    def found(**filters):
        page = client.get("/api/games", params=filters).json()
        assert page["all_games"] == 4 and sorted(page["time_classes"]) == ["blitz", "rapid"]
        return page["total"], [int(g["url"].rsplit("/", 1)[1]) for g in page["games"]]

    assert found() == (4, [4, 3, 2, 1])
    assert found(time_class="blitz") == (2, [2, 1])
    assert found(result="won") == (2, [3, 1])
    assert found(result="lost") == (1, [2])
    assert found(result="draw") == (1, [4])
    assert found(time_class="rapid", result="won") == (1, [3])
    assert found(time_class="bullet") == (0, [])
    assert found(result="won", limit=1, offset=1) == (2, [1])
    games = client.get("/api/games").json()["games"]
    assert [g["inaccuracies"] for g in games] == [2, 0, 0, 2]  # only the user's own
    assert client.get("/api/games", params={"result": "nope"}).status_code == 422
    assert client.get("/api/games", params={"time_class": "nope"}).status_code == 422


def run(client, **changes):
    body = {"site": "chess.com", "username": "Me", "mode": "count", "count": 5,
            "time_classes": ["bullet"]} | changes
    response = client.post("/api/import", json=body)
    assert response.status_code == 200, response.text
    return [json.loads(line) for line in response.text.splitlines()]


def test_import_route(conn, monkeypatch):
    def fetch(username, filters):
        yield PlayerFound()
        yield Skipped("variant")
        yield chesscom.to_game(samples.chesscom(), username)

    monkeypatch.setitem(main.FETCHERS, "chess.com", fetch)
    client = TestClient(main.app)
    last = run(client)[-1]
    assert last == {"type": "done", "saved": 1, "already_had": 0, "skipped": {"variant": 1}}
    assert run(client)[-1]["already_had"] == 1
    account = client.get("/api/accounts").json()[0]
    assert account["username"] == "me" and account["last_synced"]
    listed = client.get("/api/games").json()
    assert listed["total"] == 1 and listed["games"][0]["color"] == "white"
    assert run(client, username="a/b")[-1]["type"] == "error"


def test_import_rejects_bad_filters(conn):
    client = TestClient(main.app)
    base = {"site": "chess.com", "username": "me", "time_classes": ["bullet"]}
    for bad in (
        {"mode": "count"},
        {"mode": "dates"},
        {"mode": "dates", "since": "2024-02-01T00:00:00Z", "until": "2024-01-01T00:00:00Z"},
        {"mode": "count", "count": 5, "time_classes": []},
        {"mode": "count", "count": 5, "time_classes": ["classical"]},
    ):
        assert client.post("/api/import", json=base | bad).status_code == 422


def test_paste_route(conn):
    client = TestClient(main.app)
    store.get_or_create_account(conn, USER_A, "lichess", "Me")
    good = ('[Site "https://lichess.org/abcd1234/black"]\n[White "Me"]\n[Black "X"]\n'
            '[Result "0-1"]\n\n1. f3 e5 2. g4 Qh4# 0-1')
    no_link = '[White "Y"]\n[Result "1-0"]\n\n1. e4 1-0'
    preview = client.post("/api/pgn/preview", json={"pgn": f"{good}\n\n{no_link}\n\n1. e4 *"}).json()
    assert [g["error"] for g in preview["games"]] == [None, None, "unfinished"]
    assert [g["suggested_color"] for g in preview["games"]] == ["white", None, None]
    body = {"games": [{"pgn": g["pgn"], "color": "white"} for g in preview["games"][:2]]}
    assert client.post("/api/pgn/import", json=body).json()["saved"] == 2
    assert client.post("/api/pgn/import", json=body).json()["already_had"] == 2


def test_missing_database_url(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    response = TestClient(main.app).get("/api/games")
    assert response.status_code == 500 and "DATABASE_URL" in response.json()["detail"]
