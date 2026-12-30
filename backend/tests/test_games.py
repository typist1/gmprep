import json
from datetime import UTC, datetime

import psycopg
import pytest
from fastapi.testclient import TestClient

from app import main
from app.features import games
from app.features.importing import accounts, by_username, saving
from app.sites import chesscom
from app.sites.common import PlayerFound, Skipped

from . import samples
from .conftest import MIGRATIONS, USER_A, USER_B

def count(conn, table):
    return conn.execute(f"select count(*) as n from public.{table}").fetchone()["n"]


def test_saving_twice_adds_nothing(conn):
    game = chesscom.to_game(samples.chesscom(), "me")
    assert saving.save_game(conn, USER_A, game, "white") is True
    assert saving.save_game(conn, USER_A, game, "white") is False
    assert (count(conn, "games"), count(conn, "user_games"), count(conn, "moves")) == (1, 1, 4)
    row = conn.execute("select * from public.moves where ply = 3").fetchone()
    assert (row["uci"], row["clock_seconds"], row["time_spent"]) == ("g2g4", 50, 12)


def test_failed_move_leaves_no_game(conn):
    game = chesscom.to_game(samples.chesscom(), "me")
    game.moves[2]["color"] = "black"  # breaks the ply/color check
    with pytest.raises(psycopg.errors.CheckViolation):
        saving.save_game(conn, USER_A, game, "white")
    assert (count(conn, "games"), count(conn, "user_games"), count(conn, "moves")) == (0, 0, 0)


@pytest.mark.parametrize(
    ("status", "color", "expected"),
    [("second", "black", "first"), ("second", "white", "second"), ("pending", "black", "pending")],
)
def test_second_user_shares_game(conn, status, color, expected):
    game = chesscom.to_game(samples.chesscom(), "me")
    saving.save_game(conn, USER_A, game, "white")
    conn.execute("update public.games set status = %s", (status,))
    assert saving.save_game(conn, USER_B, game, color) is True
    assert (count(conn, "games"), count(conn, "user_games"), count(conn, "moves")) == (1, 2, 4)
    assert conn.execute("select status from public.games").fetchone()["status"] == expected


def test_users_only_see_their_games(conn):
    saving.save_game(conn, USER_A, chesscom.to_game(samples.chesscom(), "me"), "white")
    assert games.list_games(conn, USER_A, 50, 0)["total"] == 1
    assert games.list_games(conn, USER_B, 50, 0) == {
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
        saving.save_game(conn, user, game, color)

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


def test_finding_a_game(conn):
    def add(number, opponent, opening, color="white", ended="resigned", code="B12"):
        url = f"https://www.chess.com/game/live/{number}"
        game = chesscom.to_game(samples.chesscom(url=url, end_time=1_700_000_000 + number), "me")
        game.white, game.black = ("me", opponent) if color == "white" else (opponent, "me")
        game.opening_name, game.opening_code, game.ended = opening, code, ended
        game.result = "black" if color == "white" else "white"  # all lost
        saving.save_game(conn, USER_A, game, color)

    add(1, "tal_1960", "Caro Kann Defense Fantasy Variation", ended="timeout")
    add(2, "Botvinnik", "Caro-Kann Defense: Fantasy Variation", "black")
    add(3, "rock-tal", "Queen's Gambit Declined", ended="timeout")
    add(4, "talx1960", "Grünfeld Defense")
    add(5, None, None)
    conn.execute(
        "update public.user_games set reviewed_at = now() where game_id ="
        " (select id from public.games where url like '%/1')"
    )
    client = TestClient(main.app)

    def found(search="", **filters):
        page = client.get("/api/games", params={"search": search} | filters).json()
        assert page["total"] == len(page["games"]) and page["all_games"] == 5
        return [int(game["url"].rsplit("/", 1)[1]) for game in page["games"]]

    assert found("caro-kann") == found("Caro Kann") == found("fantasy  CARO") == [2, 1]
    assert found("queens gambit") == found("queen’s") == [3]
    assert found("grunfeld") == found("GRÜNFELD") == [4]
    assert found("tal caro") == [1]  # one word from each
    assert found("tal_") == [1] and found("%") == found("_9") == found("\\") == []
    assert found("me") == []  # my own name is in every game
    assert found("b12") == [5]  # the code only where the row shows it
    assert found("  ") == [5, 4, 3, 2, 1]
    assert found(result="lost-on-time") == [3, 1]
    assert found(unreviewed=True) == [5, 4, 3, 2]
    assert found("caro", result="lost-on-time", unreviewed=True) == []
    assert client.get("/api/games", params={"search": "x" * 101}).status_code == 422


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

    monkeypatch.setitem(by_username.FETCHERS, "chess.com", fetch)
    client = TestClient(main.app)
    last = run(client)[-1]
    assert last == {"type": "done", "saved": 1, "already_had": 0, "skipped": {"variant": 1},
                    "more": False}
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
    accounts.get_or_create_account(conn, USER_A, "lichess", "Me", {"blitz"})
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


def test_newest_import_comes_first(conn):
    def add(number, imported_at):
        data = samples.chesscom(
            url=f"https://www.chess.com/game/live/{number}", end_time=1_700_000_000 + number
        )
        game = chesscom.to_game(data, "me")
        saving.save_game(conn, USER_A, game, "white", imported_at=imported_at)

    first, second = datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 1, 2, tzinfo=UTC)
    add(3, first), add(4, first)
    add(2, second), add(1, second)  # older games, imported later
    listed = games.list_games(conn, USER_A, 50, 0)["games"]
    assert [game["url"][-1] for game in listed] == ["2", "1", "4", "3"]


def test_marking_a_game_reviewed(conn, monkeypatch):
    game = chesscom.to_game(samples.chesscom(), "me")
    saving.save_game(conn, USER_A, game, "white")
    saving.save_game(conn, USER_B, game, "black")
    client = TestClient(main.app)
    game_id = client.get("/api/games").json()["games"][0]["id"]

    def mark(value):
        return client.post(f"/api/games/{game_id}/reviewed", json={"reviewed": value}).status_code

    def shown():
        listed = client.get("/api/games").json()["games"][0]["reviewed"]
        assert client.get(f"/api/games/{game_id}").json()["reviewed"] == listed
        return listed

    assert not shown()
    assert mark(True) == 204 and shown()
    monkeypatch.setenv("user_id", USER_B)
    assert not shown()  # each user has their own mark
    monkeypatch.setenv("user_id", USER_A)
    assert mark(False) == 204 and not shown()
    assert client.post("/api/games/999/reviewed", json={"reviewed": True}).status_code == 404


def test_migration_groups_old_imports(conn):
    """Games saved before `imported_at` existed are grouped by when they were saved."""
    for number in range(4):
        url = f"https://www.chess.com/game/live/{number}"
        saving.save_game(conn, USER_A, chesscom.to_game(samples.chesscom(url=url), "me"), "white")
    conn.execute("alter table public.user_games drop column imported_at, drop column reviewed_at")
    conn.execute(
        "update public.games set created_at = '2026-01-01 10:00+00'::timestamptz"
        " + (array[0, 4, 8, 60])[right(url, 1)::int + 1] * interval '1 minute'"
    )
    conn.execute(next(MIGRATIONS.glob("*_add_imported_and_reviewed.sql")).read_text())
    rows = conn.execute(
        "select ug.imported_at from public.user_games ug join public.games g on g.id = ug.game_id"
        " order by g.url"
    ).fetchall()
    minutes = [(row["imported_at"] - rows[0]["imported_at"]).seconds // 60 for row in rows]
    assert minutes == [0, 0, 0, 60]
