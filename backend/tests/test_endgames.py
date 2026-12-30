"""The tablebase's answers here are made up from a board, in the shape it really sends."""

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import chess
import pytest
import requests
from fastapi.testclient import TestClient

from app import main
from app.errors import Unavailable
from app.features import training
from app.features.endgames import exercises, tablebase
from app.features.endgames.exercises import remember
from app.features.endgames.tablebase import keeping, read
from app.features.endgames.theory import THEORY

from .conftest import USER_A, USER_B
from .test_sites import FakeResponse
from .test_worker import add_game

FACTS = json.loads((Path(__file__).parent / "endgame_facts.json").read_text())
TODAY = datetime.now(timezone.utc).date()
DAY = {"today": str(TODAY), "zone": "UTC"}
LUCENA = "1K6/1P1k4/8/8/8/8/r7/2R5 w - -"
OPPOSITION = "8/8/3k4/8/3PK3/8/8/8 b - -"


def answer(position, result, others=None, mates=None):
    """What the tablebase says: this result, for the side to move. `others` gives moves
    another category than the one that keeps it, from the side that moves after them."""
    others, mates = others or {}, mates or {}
    keep = {"win": "loss", "draw": "draw", "loss": "win"}[result]
    moves = [
        {"uci": move.uci(), "category": others.get(move.uci(), keep), "dtm": mates.get(move.uci())}
        for move in chess.Board(f"{position} 0 1").legal_moves
    ]
    return {"category": result, "dtz": 1, "dtm": None, "moves": moves}


@pytest.fixture
def web(monkeypatch):
    """Answers by position. The others are a win for White whatever is played, or a draw if
    `usual` says so."""
    web = SimpleNamespace(pages={}, calls=[], usual="win")

    def get(url, params, headers, timeout):
        position = params["fen"].removesuffix(" 0 1")
        web.calls.append(position)
        result = web.usual
        if result == "win" and position.split()[1] == "b":
            result = "loss"
        page = web.pages.get(position) or answer(position, result)
        return page if isinstance(page, FakeResponse) else FakeResponse(page)

    monkeypatch.setattr(tablebase.requests, "get", get)
    monkeypatch.setattr(tablebase.time, "sleep", lambda _: None)
    monkeypatch.setattr(tablebase, "tablebase", tablebase.Tablebase())
    return web


@pytest.fixture
def stockfish(monkeypatch):
    class Fake:
        likes = []

        async def check(self, board, depth, seconds, count):
            return {"lines": [{"move": uci} for uci in self.likes]}

    fake = Fake()
    monkeypatch.setattr(main.live, "check", fake.check)
    return fake


@pytest.fixture
def client(conn):
    return TestClient(main.app)


def after(position, *moves):
    board = chess.Board(f"{position} 0 1")
    for uci in moves:
        board.push_uci(uci)
    return board.epd()


def send(client, key, *moves, status=200, path="move", today=TODAY):
    response = client.post(
        f"/api/endgames/{path}", params=DAY | {"today": str(today)},
        json={"key": key, "moves": moves},
    )
    assert response.status_code == status, response.text
    return response.json()


def listed(client):
    return client.get("/api/endgames", params=DAY).json()


def tries(conn):
    return conn.execute("select day, kept from public.endgame_tries order by day").fetchall()


# --- The ones to know ---


def test_every_known_endgame_was_checked():
    assert {known.key for known in THEORY} == set(FACTS) and len(FACTS) == len(THEORY)
    for known in THEORY:
        facts = FACTS[known.key]
        board = chess.Board(f"{known.position} 0 1")
        assert board.is_valid() and board.epd() == known.position, known.key
        assert (facts["position"], facts["result"]) == (known.position, known.goal), known.key
        legal = {move.uci() for move in board.legal_moves}
        assert len(legal) == facts["legal"] and set(facts["keep"]) <= legal, known.key
        # With nothing to do wrong it wouldn't be an exercise.
        assert 0 < len(facts["keep"]) < len(legal), known.key


# --- Reading an answer ---


def test_results_are_for_the_side_that_moves():
    found = read(LUCENA, answer(LUCENA, "win", {"c1a1": "win", "c1b1": "draw"}))
    results = {move["uci"]: move["result"] for move in found["moves"]}
    assert (found["result"], results["c1c4"], results["c1a1"], results["c1b1"]) == (
        "win", "win", "loss", "draw")
    assert len(keeping(found)) == len(results) - 2


def test_the_fifty_move_rule_makes_a_draw():
    found = read(LUCENA, answer(LUCENA, "win", {"c1a1": "blessed-loss", "c1b1": "cursed-win"}))
    results = {move["uci"]: move["result"] for move in found["moves"]}
    assert results["c1a1"] == results["c1b1"] == "draw"


def test_answers_are_kept_for_good(conn, web):
    assert tablebase.look_up(LUCENA) == tablebase.look_up(LUCENA)
    assert web.calls == [LUCENA]


def test_nothing_is_asked_after_a_429(conn, web):
    web.pages[LUCENA] = FakeResponse(status=429)
    for position in (LUCENA, OPPOSITION):
        with pytest.raises(Unavailable, match="slow down"):
            tablebase.look_up(position)
    assert web.calls == [LUCENA]


def test_an_answer_for_another_position_is_refused(conn, web):
    web.pages[LUCENA] = answer(OPPOSITION, "draw")
    with pytest.raises(Unavailable, match="can't read"):
        tablebase.look_up(LUCENA)


# --- Playing ---


def test_a_right_move_gets_the_reply_that_holds_longest(client, web):
    at = after(LUCENA, "c1d1")
    web.pages[at] = answer(at, "loss", mates={"d7c6": 20, "d7e6": 41, "d7e7": 30})
    for move in web.pages[at]["moves"]:
        move["dtm"] = move["dtm"] or 1
    found = send(client, "lucena", "c1d1")
    assert (found["result"], found["kept"], found["reply"], found["ended"]) == (
        "win", True, "d7e6", None)
    assert found["idea"] is None and found["next_due"] is None


def throws_it_away(web, position, refuting):
    """The side to move turns it around, but only with one move."""
    page = answer(position, "win", {
        move.uci(): "draw"
        for move in chess.Board(f"{position} 0 1").legal_moves if move.uci() != refuting
    })
    page["moves"].sort(key=lambda move: move["category"] != "loss")  # best first
    web.pages[position] = page


def test_a_wrong_move_shows_what_punishes_it(conn, client, web):
    throws_it_away(web, after(LUCENA, "c1c2"), "a2c2")
    found = send(client, "lucena", "c1c2")
    assert (found["result"], found["kept"], found["reply"], found["ended"]) == (
        "loss", False, "a2c2", "slipped")
    assert found["next_due"] == str(TODAY + timedelta(1)) and found["idea"] is None


def test_getting_it_right_after_a_miss_still_comes_back_tomorrow(conn, client, web):
    throws_it_away(web, after(LUCENA, "c1c2"), "a2c2")
    send(client, "lucena", "c1c2")
    found = send(client, "lucena", "c1d1", "a2d2", "d1d2")
    assert found["kept"] and found["next_due"] == str(TODAY + timedelta(1))
    assert tries(conn) == [{"day": TODAY, "kept": False}]


def test_a_win_ends_once_only_the_king_is_left(conn, client, web):
    found = send(client, "lucena", "c1d1", "a2d2", "d1d2")
    assert (found["ended"], found["kept"]) == ("finished", True)
    assert found["next_due"] == str(TODAY + timedelta(7)) and found["idea"]
    assert tries(conn) == [{"day": TODAY, "kept": True}]


THERE_AND_BACK = ["c1c3", "a2a3", "c3c1", "a3a2"]


def test_repeating_three_times_gives_a_win_away(client, web):
    # The third time comes with the reply.
    at = after(LUCENA, *THERE_AND_BACK, *THERE_AND_BACK[:3])
    web.pages[at] = answer(at, "loss")
    web.pages[at]["moves"].sort(key=lambda move: move["uci"] != "a3a2")
    found = send(client, "lucena", *THERE_AND_BACK, *THERE_AND_BACK[:3])
    assert (found["ended"], found["kept"], found["result"]) == ("repetition", False, "draw")


def test_repeating_three_times_holds_a_draw(client, web, stockfish):
    web.usual = "draw"
    there = ["d6e6", "e4f4", "e6d6", "f4e4"]
    found = send(client, "opposition", *there, *there[:2], "e6d6")
    assert found["kept"] and found["ended"] is None
    stockfish.likes = ["f4e4"]  # the only one it likes, so it repeats
    found = send(client, "opposition", *there, *there[:3])
    assert (found["ended"], found["kept"]) == ("repetition", True)


def test_fifteen_moves_are_enough_for_a_draw(client, web, stockfish):
    web.usual = "draw"
    board, moves = chess.Board(f"{OPPOSITION} 0 1"), []
    while not moves or (found := send(client, "opposition", *moves))["ended"] is None:
        if moves:
            moves.append(found["reply"])
            board.push_uci(found["reply"])
        # Anything that keeps the pawn on the board and isn't a draw by the rules.
        for move in board.legal_moves:
            board.push(move)
            if not board.is_repetition(3) and len(board.piece_map()) == 3:
                break
            board.pop()
        moves.append(move.uci())
    assert (found["ended"], len(moves)) == ("held", 29)


def test_the_reply_never_loses_a_drawn_position(client, web, stockfish):
    web.usual = "draw"
    at = after(OPPOSITION, "d6e6")
    web.pages[at] = answer(at, "draw", {"e4d3": "win", "e4e3": "win"})
    stockfish.likes = ["e4d3", "e4e3", "d4d5"]
    assert send(client, "opposition", "d6e6")["reply"] == "d4d5"
    stockfish.likes = []  # another tab took it
    assert send(client, "opposition", "d6e6")["reply"] not in ("e4d3", "e4e3")


def test_asking_counts_as_a_miss(conn, client, web):
    web.pages[LUCENA] = answer(LUCENA, "win", {"c1a1": "win"})
    found = send(client, "lucena", path="show")
    assert "c1a1" not in found["moves"] and "c1c4" in found["moves"] and found["idea"]
    assert tries(conn) == [{"day": TODAY, "kept": False}]


def test_without_lichess_nothing_is_saved(conn, client, web, monkeypatch):
    def fail(*_, **__):
        raise requests.ConnectionError

    monkeypatch.setattr(tablebase.requests, "get", fail)
    assert "connection" in send(client, "lucena", "c1c4", status=503)["detail"]
    assert "connection" in send(client, "lucena", path="show", status=503)["detail"]
    assert tries(conn) == []
    assert len(listed(client)["endgames"]) == len(THEORY)


def test_impossible_requests(client, web):
    send(client, "lucena", "c1h6", status=422)
    send(client, "lucena", "c1c4", "a2a3", status=422)
    send(client, "lucena", "c1c4", path="show", status=422)
    send(client, "nothing", "c1c4", status=404)
    send(client, "lucena", "c1c4", status=422, today=date(2020, 1, 1))


# --- From my games ---


def slip(conn, number, played="c1c2", ply=1, position=LUCENA, **changes):
    """A game where I play this in the endgame."""
    game_id = add_game(conn, number)
    values = {"fen_before": f"{position} 0 50", "uci": played, "label": "blunder"} | changes
    conn.execute(
        "update public.moves set fen_before = %(fen_before)s, uci = %(uci)s, label = %(label)s"
        " where game_id = %(game)s and ply = %(ply)s",
        values | {"game": game_id, "ply": ply},
    )
    return game_id


def check_all(client):
    while client.post("/api/endgames/check").json()["to_check"]:
        pass


def mine(client):
    return [row["key"] for row in listed(client)["endgames"] if "game_id" in row]


def test_only_moves_that_gave_the_result_away(conn, client, web):
    web.pages[LUCENA] = answer(LUCENA, "win", {"c1c2": "win", "c1c3": "draw"})
    lost, drew = slip(conn, 1, "c1c2"), slip(conn, 2, "c1c3")
    slip(conn, 3, "c1c4")  # still a win, whatever Stockfish thought
    slip(conn, 4, "c1c2", label="good")
    slip(conn, 5, "e2e4", position=" ".join(chess.STARTING_FEN.split()[:4]))
    assert listed(client)["to_check"] == 3 and mine(client) == []
    check_all(client)
    assert web.calls == [LUCENA]  # the same position in all of them
    assert sorted(mine(client)) == [f"{lost}-1", f"{drew}-1"]
    assert listed(client)["next"] == mine(client)[0]


def test_one_per_game_where_it_first_went_wrong(conn, client, web):
    game_id = slip(conn, 1, "c1c4")
    later = "1K6/1P1k4/8/8/2R5/8/r7/8 w - -"
    conn.execute(
        "update public.moves set fen_before = %s, uci = 'c4c2', label = 'mistake'"
        " where game_id = %s and ply = 3", (f"{later} 0 51", game_id),
    )
    web.pages[later] = answer(later, "win", {"c4c2": "win"})
    check_all(client)
    assert mine(client) == [f"{game_id}-3"]


def test_it_tells_what_i_played_only_after_i_play_it_again(conn, client, web):
    web.pages[LUCENA] = answer(LUCENA, "win", {"c1c2": "win"})
    key = f"{slip(conn, 1)}-1"
    check_all(client)
    shown = next(row for row in listed(client)["endgames"] if row["key"] == key)
    assert (shown["goal"], shown["color"], shown["fen"]) == ("win", "white", f"{LUCENA} 0 1")
    assert "c1c2" not in str(shown)
    throws_it_away(web, after(LUCENA, "c1c2"), "a2c2")
    assert send(client, key, "c1c2")["original"] is True
    assert send(client, "lucena", "c1c2")["original"] is False


def test_positions_the_tablebase_does_not_know(conn, client, web):
    web.pages[LUCENA] = answer(LUCENA, "win", {"c1c2": "unknown"})
    slip(conn, 1)
    check_all(client)
    assert listed(client)["to_check"] == 0 and mine(client) == []


def test_games_and_tries_of_others_stay_theirs(conn, client, web, monkeypatch):
    web.pages[LUCENA] = answer(LUCENA, "win", {"c1c2": "win"})
    key = f"{slip(conn, 1)}-1"
    check_all(client)
    send(client, "lucena", path="show")
    monkeypatch.setenv("user_id", USER_B)
    assert mine(client) == [] and listed(client)["session"]["done"] == 0
    send(client, key, "c1c4", status=404)


# --- When it comes back ---


def test_rests_longer_each_time():
    day = date(2026, 1, 1)
    rows = []
    for kept, rest in ((True, 7), (True, 30), (True, 90), (True, 90), (False, 1), (True, 7)):
        rows.append({"day": day, "kept": kept})
        # A try before it's due changes nothing.
        assert remember(rows).due == day + timedelta(rest)
        if rest > 1:
            early = [*rows, {"day": day + timedelta(1), "kept": False}]
            assert remember(early).due == day + timedelta(rest)
        day += timedelta(rest)


def add_try(conn, key, days_ago, kept=True):
    exercises.save(conn, USER_A, FACTS[key]["position"], TODAY - timedelta(days_ago), kept, [])


def test_missed_ones_come_first_then_new_ones(conn, client):
    assert listed(client)["next"] == THEORY[0].key
    add_try(conn, "lucena", 8)
    add_try(conn, "vancura", 1, kept=False)
    assert listed(client)["next"] == "vancura"
    add_try(conn, "vancura", 0)
    assert listed(client)["next"] == "lucena"


def test_a_step_once_a_week(conn):
    def step():
        found = exercises.step(conn, USER_A, training.Day(TODAY, "UTC"))
        return found.done, found.total

    assert step() == (0, 0)  # never started with them
    add_try(conn, "lucena", 0)
    assert step() == (0, 0)
    add_try(conn, "philidor", 6)
    assert step() == (0, 0)
    for key in ("vancura", "skewer"):
        add_try(conn, key, 0)
    assert step() == (3, 3)
    conn.execute("delete from public.endgame_tries")
    add_try(conn, "lucena", 7)
    assert step() == (0, 3)
    add_try(conn, "philidor", 0)
    assert step() == (1, 3)
