import random
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import main
from app.features import progress
from app.shared import Day

from .conftest import USER_A, USER_B
from .test_worker import add_game

TODAY = datetime.now(timezone.utc).date()
START = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
ZONE = "UTC"


@pytest.fixture
def client(conn):
    return TestClient(main.app)


def load(client, **only):
    response = client.get("/api/progress", params={"today": str(TODAY), "zone": ZONE} | only)
    assert response.status_code == 200, response.text
    return response.json()


def add_games(conn, count, first=0, user=USER_A, color="white", bad=lambda number: 2, **game):
    """One game an hour. Each has 10 moves of the user in play, `bad(number)` of them blunders."""
    row = {
        "source": "chess.com", "white": "Me", "black": "them", "result": color, "ended": "resigned",
        "time_class": "blitz", "base_time": 180, "increment": 2, "rated": True, "status": "second",
        "white_rating": 1500, "black_rating": 1600, "ply_count": 20, "pgn": "", "final_fen": "",
        "first_depth": 14, "second_depth": 18, "stockfish_version": "Stockfish 19",
    } | game
    for number in range(first, first + count):
        values = {name: value(number) if callable(value) else value for name, value in row.items()}
        values["date_played"] = START + timedelta(hours=number)
        game_id = conn.execute(
            f"insert into public.games ({', '.join(values)}) values"
            f" ({', '.join(f'%({name})s' for name in values)}) returning id", values,
        ).fetchone()["id"]
        conn.execute("insert into public.user_games values (%s, %s, null, %s)", (user, game_id, color))
        conn.cursor().executemany(
            "insert into public.moves (game_id, ply, color, san, uci, fen_before, cp_after,"
            " win_before, label) values (%s, %s, %s, 'e4', 'e2e4', 'x', 0, 85, %s)",
            [
                (game_id, ply, "white" if ply % 2 else "black",
                 "blunder" if (ply + 1) // 2 <= bad(number) else "good")
                for ply in range(1, 21) if (ply % 2 == 1) == (color == "white")
            ],
        )


def part(found, key):
    return next(item for item in found["measures"] if item["key"] == key)


# --- The test of a change ---


def test_a_change_has_to_beat_luck():
    often, half, rarely = ([(int(n < hits), 1) for n in range(100)] for hits in (30, 22, 8))
    assert progress.change(often, half)[0] == "same"
    assert progress.change(often, rarely)[0] == "down"
    assert progress.change(rarely, often)[0] == "up"


def test_moves_of_one_game_are_not_separate_evidence():
    even = [(2, 20)] * 100
    wild = [(20, 20)] * 14 + [(1, 20)] * 86  # as many bad moves as 0.18 each, in a few games
    assert progress.change(even, [(4, 20)] * 100)[0] == "up"
    assert progress.change(even, wild)[0] == "same"


def test_nothing_happening_is_not_certain():
    rate, error = progress.spread([(0, 1)] * 100)
    assert rate == 0 and error > 0
    assert progress.change([(0, 1)] * 100, [(int(n < 3), 1) for n in range(100)])[0] == "same"


def test_luck_alone_rarely_counts_as_a_change():
    dice = random.Random(1)
    games = lambda: [(int(dice.random() < 0.22), 1) for _ in range(100)]
    assert sum(progress.change(games(), games())[0] != "same" for _ in range(1000)) < 25


# --- Groups ---


def test_says_nothing_before_two_full_groups(conn, client):
    add_games(conn, 199)
    found = load(client)
    assert found["to_next"] == 1
    for item in found["measures"]:
        assert item["headline"] == "Too early to compare" and len(item["points"]) == 1
    assert part(found, "bad")["note"] == "20 in 100 moves so far."


def test_only_full_groups_count(conn, client):
    """The last 50 games are much worse, but their group isn't full yet."""
    add_games(conn, 200)
    before = load(client)["measures"]
    add_games(conn, 50, first=200, bad=lambda number: 9, result="black", ended="timeout")
    found = load(client)
    assert found["measures"] == before and found["to_next"] == 50


def test_fewer_bad_moves_and_losses_on_time(conn, client):
    add_games(conn, 100, bad=lambda n: 3 + n % 2, ended="timeout",
              result=lambda n: "black" if n % 2 else "white")
    add_games(conn, 100, first=100, bad=lambda n: 1 + n % 2)
    found = load(client)
    bad, time, ahead = (part(found, key) for key in ("bad", "time", "ahead"))
    assert bad["headline"] == "You play bad moves less often than you did"
    assert bad["note"].startswith("15 in 100 moves in the newest group, 35 in the first. ")
    # Winning on time is not losing on time.
    assert [(point["count"], point["of"]) for point in time["points"]] == [(50, 100), (0, 100)]
    assert time["headline"] == "You lose on time less often than you did"
    assert ahead["headline"] == "You win more of your winning games than you did"
    assert time["points"][0]["from"] == "2026-01-01"


def test_more_history_compares_thirds(conn, client):
    """One odd first group can't make a trend by itself once there are others next to it."""
    add_games(conn, 600, bad=lambda n: 1)
    assert "in the newest 2 groups, 10 in the first 2." in part(load(client), "bad")["note"]


def test_waits_until_a_group_is_analyzed(conn, client):
    add_games(conn, 200, status=lambda n: "first" if n == 0 else "failed" if n == 101 else "second")
    found = load(client)
    bad = part(found, "bad")
    assert len(bad["points"]) == 1 and bad["points"][0]["of"] == 99 * 10
    assert bad["note"].endswith("1 game is still being analyzed.")
    assert len(part(found, "time")["points"]) == 2  # needs no analysis


def test_other_stockfish_settings_are_never_compared(conn, client):
    """100 games at depth 16, a group with both, then two at 18. Fewer mistakes found at 16
    isn't the user getting worse."""
    add_games(conn, 400, bad=lambda n: 1 if n < 150 else 4,
              second_depth=lambda n: 16 if n < 150 else 18)
    bad = part(load(client), "bad")
    assert [point["rate"] for point in bad["points"]] == [0.4, 0.4]
    assert bad["headline"].startswith("No clear change") and "2 groups are left out" in bad["note"]


# --- Which games ---


def test_clocks_and_accounts_are_never_mixed(conn, client):
    add_games(conn, 30)
    add_games(conn, 25, base_time=300, increment=0)
    add_games(conn, 22, white="other")
    add_games(conn, 21, source="lichess")
    add_games(conn, 5, time_class="daily", base_time=None, increment=None)  # too few to list
    found = load(client)
    assert [(kind["name"], kind["games"]) for kind in found["kinds"]] == [
        ("Blitz 3+2 on Chess.com as me", 30), ("Blitz 5+0 on Chess.com as me", 25),
        ("Blitz 3+2 on Chess.com as other", 22), ("Blitz 3+2 on Lichess", 21),
    ]
    assert load(client, kind=found["kinds"][1]["key"])["kind"] == found["kinds"][1]["key"]
    assert load(client, kind="nonsense")["kind"] == found["kind"]


def test_only_my_rated_games_count(conn, client):
    add_games(conn, 100, user=USER_B)
    add_games(conn, 3, rated=False)
    add_games(conn, 3, source="pgn")
    found = load(client)
    assert found["kinds"] == [] and found["measures"] == [] and found["rating"] is None
    add_games(conn, 1, color="black", black="ME")
    assert load(client)["kinds"][0]["name"] == "Blitz 3+2"


def test_rating_is_the_last_of_each_day(conn, client):
    add_games(conn, 100, white_rating=lambda n: None if n == 99 else 1500 + n)
    found = load(client)["rating"]
    # The first day has 12 games, from noon.
    assert found["days"][0] == {"day": "2026-01-01", "rating": 1511}
    assert found["days"][-1]["rating"] == 1598 and found["swing"] == 98


# --- Practice ---


def test_practice_by_week(conn, client):
    add_games(conn, 1)
    move = conn.execute("select id, game_id from public.moves limit 1").fetchone()
    puzzle = conn.execute(
        "insert into public.mistakes (game_id, move_id, top_moves, is_puzzle)"
        " values (%s, %s, '[]', true) returning id", (move["game_id"], move["id"]),
    ).fetchone()["id"]
    noon = datetime.combine(TODAY, datetime.min.time(), timezone.utc)
    for user, days, line in (
        (USER_A, 0, []), (USER_A, 0, []), (USER_A, 0, ["e2e4"]), (USER_A, 7, []), (USER_B, 1, []),
    ):
        conn.execute(
            "insert into public.attempts (user_id, mistake_id, move_tried, correct, line,"
            " attempted_at) values (%s, %s, 'e2e4', true, %s, %s)",
            (user, puzzle, line, noon - timedelta(days)),
        )
    conn.execute(
        "insert into public.puzzle_progress values (%s, %s, %s, 21, 3)", (USER_A, puzzle, TODAY)
    )
    found = load(client)["practice"]
    assert found["days"] == found["last_28"] == 2
    # Trying the same puzzle again, or going on with it, is still one puzzle.
    assert [(week["days"], week["amounts"]["Puzzles"]) for week in found["weeks"]] == [(1, 1)] * 2
    assert all(date.fromisoformat(week["start"]).weekday() == 0 for week in found["weeks"])
    assert found["puzzles"] == {"tried": 1, "learned": 1}


def test_long_practice_shows_the_last_weeks(conn, client):
    add_games(conn, 1)
    conn.execute("update public.user_games set reviewed_at = now() - interval '300 days'")
    found = load(client)["practice"]
    assert len(found["weeks"]) == progress.SHOWN and found["days"] == 1 and found["last_28"] == 0


def test_every_kind_of_practice_is_counted(conn):
    """Fills each table, so a query that only fails once it finds something is caught."""
    game_id = add_game(conn)
    move_id = conn.execute("select min(id) as id from public.moves").fetchone()["id"]
    mistake_id = conn.execute(
        "insert into public.mistakes (game_id, move_id, top_moves) values (%s, %s, '[]')"
        " returning id", (game_id, move_id),
    ).fetchone()["id"]
    for table, values in {
        "attempts (user_id, mistake_id, move_tried, correct)": (mistake_id, "e2e4", True),
        "drill_tries (user_id, position, move, day)": ("start", "e2e4", TODAY),
        "playouts (user_id, game_id, ply, moves, ended, converted)":
            (game_id, 1, ["e2e4"], "held", True),
        "clock_tries (user_id, move_id, good, seconds)": (move_id, True, 1),
        "spot_tries (user_id, move_id, unsafe, found)": (move_id, False, False),
        "calculations (user_id, move_id, found, held, seconds)": (move_id, False, False, 1),
        "endgame_tries (user_id, position, day, kept, moves)": ("start", TODAY, True, ["e2e4"]),
    }.items():
        places = ", ".join(["%s"] * (len(values) + 1))
        conn.execute(f"insert into public.{table} values ({places})", (USER_A, *values))
    week = progress.practice(conn, USER_A, Day(TODAY, ZONE))["weeks"][-1]
    assert week["amounts"] == dict.fromkeys(progress.AMOUNTS, 1)
