from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import main
from app.features import drills
from app.features.drills import Event, Memory, choose, inside, remember, runs
from app.features.repertoire import cards, lines

from .conftest import USER_A, USER_B
from .test_openings import add, after
from .test_repertoire import book, uci

NOW = datetime.now(timezone.utc)
TODAY = NOW.date()
DAY = {"today": str(TODAY), "zone": "UTC"}


def ago(days):
    return NOW - timedelta(days)


@pytest.fixture
def client(conn):
    return TestClient(main.app)


def drill(client, **params):
    response = client.get("/api/drills", params=DAY | params)
    assert response.status_code == 200, response.text
    return response.json()


def asked(found):
    return [ask["san"] for run in found["runs"] for ask in run["asks"]]


def attempt(client, position, move, played, **day):
    body = {"position": position, "move": move, "played": played}
    return client.post("/api/drills/tries", params=DAY | day, json=body)


def tried(conn, position, move, days, right=True, user=USER_A):
    conn.execute(
        "insert into public.drill_tries (user_id, position, move, day, played, tried_at)"
        " values (%s, %s, %s, %s, %s, %s)",
        (user, position, move, TODAY - timedelta(days), move if right else None, ago(days)),
    )


# --- When a move comes back ---


def memory(*events):
    """From rows like (day of the month, "game" or "drill", right)."""
    return remember(
        [
            Event(datetime(2026, 1, day, index), date(2026, 1, day), right, kind == "game")
            for index, (day, kind, right) in enumerate(events)
        ]
    )


def due(*events):
    found = memory(*events)
    return found.due and found.due.day


def test_right_answers_rest_longer_each_time():
    assert due((1, "game", True)) == 4
    assert due((1, "game", True), (4, "drill", True)) == 11
    assert due((1, "game", True), (5, "game", True)) == 12
    events, day = [], date(2026, 1, 1)
    for index in range(8):
        events.append(Event(datetime(2026, 1, 1, index), day, True, False))
        day = remember(events).due
    assert (day - events[-1].day).days == drills.DAYS[-1]


def test_many_games_in_a_day_are_one_review():
    assert memory(*[(1, "game", True)] * 20) == memory((1, "game", True))
    assert due((1, "game", True), (2, "game", True), (3, "drill", True)) == 4


def test_a_wrong_move_always_counts():
    # In a game it's asked the same day, in a drill it was just gone over.
    assert due((1, "game", True), (4, "game", True), (6, "game", False)) == 6
    assert due((1, "game", True), (2, "drill", False)) == 3
    lost = memory((1, "game", True), (4, "game", True), (6, "game", False), (6, "drill", True))
    assert (lost.streak, lost.due) == (1, date(2026, 1, 9))


def test_a_move_just_shown_comes_back_the_next_day():
    assert memory() == Memory()
    other = memory((1, "game", False))
    assert other.fresh and other.learned is None
    shown = memory((1, "game", False), (2, "drill", True))
    assert not shown.fresh and shown.learned == shown.tried == date(2026, 1, 2)
    assert shown.due == date(2026, 1, 3) and shown.streak == 0
    assert due((2, "drill", True), (3, "drill", True)) == 6


# --- Which moves, and in which lines ---


def deck_of(*texts, color="white", games=0):
    found = lines.Lines(book(*texts, color=color), color)
    return [
        {"color": color, "position": at, "move": found.saved[at], "line": line, "games": games,
         "name": None, "san": lines.san_of(at, found.saved[at])}
        for at, line in found.mine.items()
    ]


def sans(deck):
    return [card["san"] for card in deck]


def test_lines_share_their_first_moves():
    deck = deck_of("e4 e5 Nf3 Nc6 Bb5", "e4 c5 Nf3 d6 d4")
    found = runs(deck)
    assert [run["moves"] for run in found] == [uci("e4 c5 Nf3 d6 d4"), uci("e4 e5 Nf3 Nc6 Bb5")]
    # 1. e4 is only asked once.
    assert [len(run["asks"]) for run in found] == [3, 2]
    # Nothing after the last move that is asked.
    assert [run["moves"] for run in runs(deck[:2])] == [uci("e4 c5 Nf3")]
    both = runs(deck[:1] + deck_of("e4 c5", color="black"))
    assert [(run["color"], run["moves"]) for run in both] == [
        ("white", uci("e4")), ("black", uci("e4 c5")),
    ]


def test_the_least_known_come_first_and_new_ones_are_few():
    deck = deck_of("e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 d6 c3")
    day = date(2026, 1, 10)
    known = {card["position"]: Memory() for card in deck}
    assert sans(choose(deck, known, day, False)) == ["e4", "Nf3", "Bb5", "Ba4", "O-O"]
    assert len(choose(deck, known, day, True)) == 8
    first, second, third = (card["position"] for card in deck[:3])
    known[first] = Memory(day - timedelta(5), 3, fresh=False)
    known[second] = Memory(day, 0, fresh=False)
    known[third] = Memory(day + timedelta(1), 0, fresh=False, learned=day, tried=day)
    # One was already learned today, and the third one isn't due.
    assert sans(choose(deck, known, day, False)) == ["Nf3", "e4", "Ba4", "O-O", "Re1", "Bb3"]
    assert sans(choose(deck, known, day, True))[-1] == "Bb5"
    # A miss in a game after today's drill waits for tomorrow.
    known[second] = Memory(day, 0, fresh=False, tried=day)
    assert "Nf3" not in sans(choose(deck, known, day, False))


def test_only_a_line_and_what_follows():
    deck = deck_of("e4 e5 Nf3 Nc6 Bb5", "e4 c5 Nf3 d6 d4", "e4 e6 d4")
    assert sans(inside(deck, uci("e4 e5"))) == ["e4", "Nf3", "Bb5"]
    assert len(inside(deck, uci("e4"))) == len(deck)
    assert sans(inside(deck, uci("e4 a6"))) == ["e4"]


# --- The page ---


def test_games_and_drills_count_together(conn, client):
    for days in (1, 6, 9):
        add(conn, "1. e4 e5 2. Nf3", played=ago(days))
    add(conn, "1. e4 e5 2. Nc3", played=ago(0))
    add(conn, "1. d4", color="black", played=ago(0))  # the opponent's move says nothing
    lines.save(conn, USER_A, book("e4 e5 Nf3 Nc6 Bb5"))
    found = drill(client)
    # 1. e4 was right three times and isn't due. 2. Nf3 was missed today.
    assert (found["total"], found["due"], found["fresh"]) == (3, 1, 1)
    assert found["next_due"] > str(TODAY)
    [run] = found["runs"]
    assert run["moves"] == uci("e4 e5 Nf3 Nc6 Bb5")
    knight, bishop = run["asks"]
    assert (knight["san"], knight["ply"], knight["fresh"]) == ("Nf3", 2, False)
    assert knight["slip"]["san"] == "Nc3" and knight["slip"]["ply"] == 3
    assert knight["good"] == ["a2a3", "b1c3", "g1f3"]
    assert (bishop["san"], bishop["fresh"], bishop["slip"]) == ("Bb5", True, None)


def test_games_that_prove_nothing(conn, client):
    add(conn, "1. e4", played=None)
    add(conn, "1. e4", time_class="daily", played=ago(1))
    add(conn, "1. e4", played=ago(1), user=USER_B)
    lines.save(conn, USER_A, book("e4"))
    assert drill(client)["fresh"] == 1


def test_only_the_first_try_of_a_day_counts(conn, client):
    lines.save(conn, USER_A, book("e4 e5 Nf3"))
    first = attempt(client, lines.START, "e2e4", "d2d4").json()
    assert first == {"right": False, "next_due": str(TODAY + timedelta(1))}
    again = attempt(client, lines.START, "e2e4", "e2e4").json()
    assert again == {"right": True, "next_due": str(TODAY + timedelta(1))}
    rows = conn.execute("select played from public.drill_tries").fetchall()
    assert rows == [{"played": "d2d4"}]
    assert asked(drill(client)) == ["Nf3"]
    tried(conn, after("e4 e5"), "g1f3", 5)
    tried(conn, after("e4 e5"), "g1f3", 4)
    assert attempt(client, after("e4 e5"), "g1f3", "g1f3").json()["next_due"] == str(
        TODAY + timedelta(7)
    )


def test_another_choice_is_a_new_card(conn, client):
    lines.save(conn, USER_A, book("e4 e5 Nf3"))
    tried(conn, after("e4 e5"), "g1f3", 1)
    tried(conn, lines.START, "e2e4", 1)
    assert drill(client)["fresh"] == 0
    lines.save(conn, USER_A, book("e4 e5 Bc4"))
    assert drill(client)["fresh"] == 1
    old = attempt(client, after("e4 e5"), "g1f3", "g1f3")
    assert old.status_code == 409 and "changed" in old.json()["detail"]
    lines.save(conn, USER_A, book("e4 e5 Nf3"))
    assert drill(client)["fresh"] == 0
    lines.save(conn, USER_A, book("d4"))  # sets 2. Nf3 aside
    assert asked(drill(client)) == ["d4"]


def test_filters(conn, client):
    lines.save(conn, USER_A, book("e4 e5 Nf3") | book("e4 c5", "d4 d5", color="black"))
    assert asked(drill(client)) == ["e4", "Nf3", "d5", "c5"]
    assert asked(drill(client, color="black")) == ["d5", "c5"]
    assert asked(drill(client, color="black", at="d2d4")) == ["d5"]
    assert {"color": "black", "name": "Sicilian Defense", "line": ["e2e4"]} not in drill(client)["openings"]
    for wrong in ({"at": "e2e4"}, {"color": "white", "at": "e2e5"}, {"color": "white", "at": "x"}):
        assert client.get("/api/drills", params=DAY | wrong).status_code == 422
    # A line I ask for is drilled even if nothing in it is due.
    attempt(client, after("d4"), "d7d5", "d7d5")
    assert asked(drill(client, color="black")) == ["c5"]
    assert asked(drill(client, color="black", at="d2d4")) == ["d5"]


def step(client):
    found = client.get("/api/training", params=DAY).json()
    [mine] = [step for step in found["steps"] if step["key"] == "drills"]
    return mine["done"], mine["total"], mine["about"]["fresh"]


def test_step_of_the_session(conn, client, monkeypatch):
    monkeypatch.setattr(drills, "SIZE", 3)
    assert step(client) == (0, 0, 0)
    lines.save(conn, USER_A, book("e4 e5 Nf3 Nc6 Bb5 a6 Ba4"))
    assert step(client) == (0, 3, 3)
    for card in cards(conn, USER_A, "white")[:2]:
        attempt(client, card["position"], card["move"], None)
    assert step(client) == (2, 3, 1)
    found = drill(client, session=True)
    assert found["session"] == {"done": 2, "total": 3} and asked(found) == ["Bb5"]
    attempt(client, after("e4 e5 Nf3 Nc6"), "f1b5", "f1b5")
    assert step(client) == (3, 3, 0)
    assert asked(drill(client, session=True)) == []
    assert asked(drill(client)) == ["Ba4"]  # going on is fine
    conn.execute("update public.drill_tries set tried_at = tried_at - interval '1 day'")
    assert client.get("/api/training", params=DAY).json()["streak"] == 1


def test_belongs_to_the_user(conn, client, monkeypatch):
    lines.save(conn, USER_A, book("e4"))
    lines.save(conn, USER_B, book("e4"))
    attempt(client, lines.START, "e2e4", "e2e4")
    monkeypatch.setenv("user_id", USER_B)
    assert drill(client)["fresh"] == 1 and step(client) == (0, 1, 1)
