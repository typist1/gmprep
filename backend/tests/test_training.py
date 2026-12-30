from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import main
from app.features import puzzles, training

from .conftest import USER_A, USER_B
from .test_evaluation import FakeEngine
from .test_puzzles import attempt, best_move, ids, one_move  # noqa: F401
from .test_worker import BAD_MOVES, add_game, run_next

TODAY = datetime.now(timezone.utc).date()
DAY = {"today": str(TODAY), "zone": "UTC"}


def analyze(conn, games):
    """Every game has two puzzles, on ply 1 and 3, and was lost."""
    engine = FakeEngine(cp=0, scores=BAD_MOVES)
    for _ in range(2 * games):
        run_next(conn, engine)


@pytest.fixture
def client(conn, one_move):  # noqa: F811
    return TestClient(main.app)


def session(client, **day):
    response = client.get("/api/training", params=DAY | day)
    assert response.status_code == 200, response.text
    return response.json()


def steps(client, **day):
    """Only the steps made here. Other features test their own."""
    found = session(client, **day)["steps"]
    mine = ("puzzles", "review")
    return {step["key"]: (step["done"], step["total"]) for step in found if step["key"] in mine}


def next_id(client):
    found = client.get("/api/training/puzzle", params=DAY).json()
    return found["puzzle"] and found["puzzle"]["id"]


def test_nothing_yet(conn, client):
    assert session(client)["streak"] == 0
    assert steps(client) == {"puzzles": (0, 0), "review": (0, 0)}
    add_game(conn)  # not analyzed, so there are no answers to show in a review
    assert steps(client) == {"puzzles": (0, 0), "review": (0, 0)}
    assert next_id(client) is None


def test_every_first_answer_counts_once(conn, client):
    add_game(conn, 1), add_game(conn, 2)
    analyze(conn, 2)
    first, second, third, fourth = ids(conn)
    assert steps(client)["puzzles"] == (0, 4)
    client.post(f"/api/puzzles/{first}/hint", json={"today": str(TODAY)})
    attempt(client, first, best_move(conn, first))  # the same puzzle again
    assert steps(client)["puzzles"] == (1, 4)
    client.post(f"/api/puzzles/{second}/reveal", json={"today": str(TODAY)})
    attempt(client, third, "f2f3")
    # Done on another day, and not due today.
    puzzles.record(conn, USER_A, fourth, True, TODAY - timedelta(1))
    assert steps(client)["puzzles"] == (3, 3)
    assert next_id(client) is None
    about = session(client)["steps"][0]["about"]
    assert about == {"next_due": str(TODAY + timedelta(1)), "due_tomorrow": 3, "tomorrow": 3}


def test_the_session_ends_but_practice_does_not(conn, client, monkeypatch):
    monkeypatch.setattr(training, "SIZE", 2)
    add_game(conn, 1), add_game(conn, 2)
    analyze(conn, 2)
    for done in (0, 1):
        assert steps(client)["puzzles"] == (done, 2)
        attempt(client, next_id(client), "f2f3")
    assert next_id(client) is None
    left = client.get("/api/puzzles/next", params={"today": str(TODAY)}).json()
    assert left["puzzle"] and left["fresh"] == 2
    puzzles.record(conn, USER_A, left["puzzle"]["id"], True, TODAY)
    assert steps(client)["puzzles"] == (2, 2)  # more than asked for is still just done


def test_order(conn, client):
    old = add_game(conn, 1, end_time=1_700_000_000)
    new = add_game(conn, 2, end_time=1_710_000_000)
    analyze(conn, 2)
    conn.execute("update public.moves set win_lost = 60 where ply = 3 and color = 'white'")
    conn.execute("update public.moves set win_lost = 20 where ply = 1")

    def puzzle(game_id, ply):
        return conn.execute(
            "select mi.id from public.mistakes mi join public.moves m on m.id = mi.move_id"
            " where m.game_id = %s and m.ply = %s", (game_id, ply)).fetchone()["id"]

    # The worst of each game first, newest game first.
    fresh = [puzzle(new, 3), puzzle(old, 3), puzzle(new, 1), puzzle(old, 1)]
    seen = []
    for _ in range(2):
        seen.append(next_id(client))
        assert next_id(client) == seen[-1]  # a reload gives the same one
        puzzles.record(conn, USER_A, seen[-1], True, TODAY)
    assert seen == fresh[:2]
    # Due ones go before new ones, and a missed one before a known one.
    puzzles.record(conn, USER_A, fresh[3], True, TODAY - timedelta(3))
    assert next_id(client) == fresh[3]
    puzzles.record(conn, USER_A, fresh[2], False, TODAY - timedelta(1))
    assert next_id(client) == fresh[2]


def test_session_puzzle_gives_nothing_away(conn, client):
    add_game(conn)
    analyze(conn, 1)
    found = client.get("/api/training/puzzle", params=DAY).json()
    assert set(found["puzzle"]) == set(puzzles.QUESTION)
    assert found["session"] == {"done": 0, "total": 2} and found["fresh"] == 2


def test_lost_game(conn, client):
    old = add_game(conn, 1, end_time=1_700_000_000)
    new = add_game(conn, 2, end_time=1_710_000_000)
    won = add_game(conn, 3, end_time=1_720_000_000)
    conn.execute("update public.games set result = 'white' where id = %s", (won,))
    analyze(conn, 3)

    def game():
        step = next(step for step in session(client)["steps"] if step["key"] == "review")
        return step["done"], step["about"]["game"]["id"]

    assert game() == (0, new)
    client.post(f"/api/games/{won}/reviewed", json={"reviewed": True})
    assert game() == (0, new)
    client.post(f"/api/games/{new}/reviewed", json={"reviewed": True})
    assert game() == (1, new)
    conn.execute("update public.user_games set reviewed_at = now() - interval '2 days'")
    conn.execute("update public.user_games set reviewed_at = null where game_id = %s", (old,))
    assert game() == (0, old)


def test_days_are_the_users_own(conn, client):
    """23:30 UTC is already the next day in Tokyo and still the same one in Chicago."""
    add_game(conn)
    analyze(conn, 1)
    late = datetime.combine(TODAY - timedelta(1), datetime.min.time(), timezone.utc)
    conn.execute("update public.user_games set reviewed_at = %s",
                 (late + timedelta(hours=23, minutes=30),))
    assert steps(client, zone="Asia/Tokyo")["review"] == (1, 1)
    assert steps(client, zone="America/Chicago")["review"] == (0, 0)
    yesterday = str(TODAY - timedelta(1))
    assert steps(client, zone="America/Chicago", today=yesterday)["review"] == (1, 1)


def test_streak():
    day = date(2026, 3, 1)
    ago = [day - timedelta(n) for n in range(10)]
    assert training.streak([], day) == 0
    assert training.streak(ago[:3], day) == 3
    assert training.streak(ago[1:4], day) == 3  # today isn't over yet
    assert training.streak(ago[2:5], day) == 0
    assert training.streak([ago[0], ago[2], ago[3]], day) == 1


def test_streak_counts_tries_and_reviews(conn, client):
    add_game(conn)
    analyze(conn, 1)
    attempt(client, ids(conn)[0], "f2f3")
    conn.execute("update public.user_games set reviewed_at = now() - interval '1 day'")
    assert session(client)["streak"] == 2


def test_belongs_to_the_user(conn, client, monkeypatch):
    add_game(conn)
    analyze(conn, 1)
    attempt(client, ids(conn)[0], "f2f3")
    monkeypatch.setenv("user_id", USER_B)
    assert session(client)["streak"] == 0
    assert steps(client) == {"puzzles": (0, 0), "review": (0, 0)}
    assert next_id(client) is None


def test_bad_days_are_refused(client):
    for wrong in ({"zone": "Mars/Base"}, {"zone": "../etc"}, {"zone": ""}, {"today": "2020-01-01"}):
        assert client.get("/api/training", params=DAY | wrong).status_code == 422
