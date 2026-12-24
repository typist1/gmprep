import json
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import main, puzzles, store

from .conftest import USER_A, USER_B
from .test_evaluation import FakeEngine
from .test_worker import BAD_MOVES, add_game, run_next

TODAY = datetime.now(timezone.utc).date()


@pytest.fixture
def client(conn):
    """One analyzed game with two puzzles, where White should have played otherwise."""
    add_game(conn)
    engine = FakeEngine(cp=0, scores=BAD_MOVES)
    run_next(conn, engine), run_next(conn, engine)
    return TestClient(main.app)


def ids(conn):
    rows = conn.execute("select id from public.mistakes order by id").fetchall()
    return [row["id"] for row in rows]


def progress(conn, puzzle_id):
    return conn.execute(
        "select next_due, interval_days, streak from public.puzzle_progress"
        " where mistake_id = %s", (puzzle_id,)).fetchone()


def best_move(conn, puzzle_id):
    row = conn.execute("select top_moves from public.mistakes where id = %s", (puzzle_id,))
    return row.fetchone()["top_moves"][0]["move"]


def attempt(client, puzzle_id, move, status=200, **extra):
    body = {"move": move, "today": str(TODAY)} | extra
    response = client.post(f"/api/puzzles/{puzzle_id}/try", json=body)
    assert response.status_code == status, response.text
    return response.json()


def next_puzzle(client):
    return client.get("/api/puzzles/next", params={"today": str(TODAY)}).json()


def test_rest_days():
    assert [puzzles.days_until_next(streak) for streak in range(6)] == [1, 3, 7, 21, 21, 21]


def test_schedule_over_time(conn, client):
    puzzle_id, day = ids(conn)[0], date(2026, 1, 1)
    rests = []
    for correct in (True, True, True, True, False, True):
        due = puzzles.record(conn, USER_A, puzzle_id, correct, day)
        rests.append((due - day).days)
        # Trying again before then is practice.
        assert puzzles.record(conn, USER_A, puzzle_id, not correct, due - timedelta(1)) == due
        day = due
    assert rests == [3, 7, 21, 21, 1, 3]
    assert progress(conn, puzzle_id)["streak"] == 1


def test_nothing_is_given_away(conn, client):
    found = next_puzzle(client)
    assert (found["total"], found["due"], found["fresh"]) == (2, 0, 2)
    puzzle_id = found["puzzle"]["id"]
    again = client.get(f"/api/puzzles/{puzzle_id}").json()
    assert again == found["puzzle"] and set(again) == set(puzzles.QUESTION)
    hidden = puzzles.load(conn, USER_A, puzzle_id)
    wrong = attempt(client, puzzle_id, hidden["uci"])
    assert wrong["answer"] is None and wrong["judgement"]["is_original"]
    assert best_move(conn, puzzle_id) not in json.dumps(wrong)


def test_question_details(conn, client):
    first, second = ids(conn)
    puzzle = client.get(f"/api/puzzles/{first}").json()
    assert (puzzle["last_move"], puzzle["time_left"]) == (None, 60)  # White's first move
    puzzle = client.get(f"/api/puzzles/{second}").json()
    assert (puzzle["last_move"], puzzle["time_left"], puzzle["time_spent"]) == ("e7e5", 61, 12)


def test_only_the_first_try_counts(conn, client):
    puzzle_id = ids(conn)[0]
    best = best_move(conn, puzzle_id)
    missed = attempt(client, puzzle_id, "f2f3", seconds=4.5)
    assert missed["next_due"] == str(TODAY + timedelta(1))
    solved = attempt(client, puzzle_id, best)
    assert solved["judgement"]["is_best"] and solved["next_due"] == missed["next_due"]
    assert solved["answer"]["move"]["uci"] == "f2f3" and solved["answer"]["game_id"]
    assert progress(conn, puzzle_id)["streak"] == 0
    tries = conn.execute(
        "select move_tried, correct, seconds_taken from public.attempts order by id").fetchall()
    assert [tuple(t.values()) for t in tries] == [("f2f3", False, 4.5), (best, True, None)]


def test_showing_the_answer(conn, client):
    first, second = ids(conn)
    body = {"today": str(TODAY)}
    shown = client.post(f"/api/puzzles/{first}/reveal", json=body).json()
    assert shown["answer"]["moves_before"] == []  # it's the first move of the game
    assert shown["answer"]["move"]["top_moves"] and shown["next_due"] == str(TODAY + timedelta(1))
    assert conn.execute("select count(*) as n from public.attempts").fetchone()["n"] == 0
    # Looking after solving it doesn't undo anything.
    attempt(client, second, best_move(conn, second))
    shown = client.post(f"/api/puzzles/{second}/reveal", json=body).json()
    assert shown["answer"]["moves_before"] == ["f2f3", "e7e5"]
    assert progress(conn, second)["streak"] == 1


def test_hint_counts_as_a_miss(conn, client):
    first, second = ids(conn)
    body = {"today": str(TODAY)}
    hint = client.post(f"/api/puzzles/{first}/hint", json=body).json()
    best = best_move(conn, first)
    assert hint == {"next_due": str(TODAY + timedelta(1)), "square": best[:2]}
    attempt(client, first, best)  # solving it afterwards doesn't undo that
    assert progress(conn, first)["streak"] == 0
    # Once it's solved, a hint is only practice.
    attempt(client, second, best_move(conn, second))
    client.post(f"/api/puzzles/{second}/hint", json=body)
    assert progress(conn, second)["streak"] == 1


def test_due_comes_before_new_and_waiting_stays_hidden(conn, client):
    first, second = ids(conn)
    puzzles.record(conn, USER_A, first, False, TODAY - timedelta(1))
    for _ in range(8):  # the pick is random
        found = next_puzzle(client)
        assert found["puzzle"]["id"] == first and (found["due"], found["fresh"]) == (1, 1)
    attempt(client, first, best_move(conn, first))
    assert next_puzzle(client)["puzzle"]["id"] == second
    attempt(client, second, "g2g4")
    done = next_puzzle(client)
    assert done["puzzle"] is None and done["total"] == 2
    assert done["next_due"] == str(TODAY + timedelta(1))


def test_failed_check_saves_nothing(conn, client, monkeypatch):
    async def busy(*_):
        return None

    monkeypatch.setattr(main.live, "check", busy)
    puzzle_id = ids(conn)[0]
    known = {top["move"] for top in puzzles.load(conn, USER_A, puzzle_id)["top_moves"]}
    unknown = next(m for m in ("a2a3", "h2h3", "b2b3") if m not in known)
    attempt(client, puzzle_id, unknown, status=409)
    attempt(client, puzzle_id, "e2e5", status=422)
    assert progress(conn, puzzle_id) is None
    assert conn.execute("select count(*) as n from public.attempts").fetchone()["n"] == 0


def test_switched_off_puzzles_keep_their_history(conn, client):
    first, _ = ids(conn)
    attempt(client, first, "f2f3")
    conn.execute("update public.mistakes set is_puzzle = false where id = %s", (first,))
    assert next_puzzle(client)["total"] == 1
    assert client.get(f"/api/puzzles/{first}").status_code == 404
    assert progress(conn, first) is not None


def test_puzzles_belong_to_their_user(conn, client, monkeypatch):
    first, _ = ids(conn)
    monkeypatch.setenv("user_id", USER_B)
    assert next_puzzle(client)["total"] == 0
    assert client.get(f"/api/puzzles/{first}").status_code == 404
    attempt(client, first, "f2f3", status=404)
    hint = client.post(f"/api/puzzles/{first}/hint", json={"today": str(TODAY)})
    assert hint.status_code == 404
    reveal = client.post(f"/api/puzzles/{first}/reveal", json={"today": str(TODAY)})
    assert reveal.status_code == 404
    # Sharing the game as the opponent doesn't share White's puzzles.
    game_id = conn.execute("select id from public.games").fetchone()["id"]
    conn.execute(
        "insert into public.user_games (user_id, game_id, color) values (%s, %s, 'black')",
        (USER_B, game_id))
    assert store.list_games(conn, USER_B, 50, 0)["total"] == 1
    assert next_puzzle(client)["total"] == 0


def test_wrong_date_is_refused(client):
    for days in (-3, 3):
        wrong = {"today": str(TODAY + timedelta(days))}
        assert client.get("/api/puzzles/next", params=wrong).status_code == 422
