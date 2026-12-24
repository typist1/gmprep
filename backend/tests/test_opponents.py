import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import main
from app.opponents import fetch
from app.opponents.prep import _by_luck, changes, openings, report, with_moves
from app.openings import visits_to
from app.parse import SkipGame

from . import samples
from .conftest import USER_A, USER_B
from .test_fetch import FakeResponse, web  # noqa: F401
from .test_openings import add, after
from .test_repertoire import uci


def theirs(line, times=1, color="black", outcome="won", time_class="blitz", **extra):
    """Games of the opponent, newest first."""
    game = {
        "url": "https://www.chess.com/game/live/1", "color": color, "outcome": outcome,
        "ended": "resigned", "time_class": time_class, "played": "2026-12-01T12:00:00+00:00",
        "rating": 1500, "rival_rating": 1500, "moves": " ".join(uci(line)),
    }
    return [game | extra] * times


def lines(rows):
    return [" ".join(row["line"]) for row in rows]


def prepare(games, saved=None, own=(), color="white"):
    return report(games, list(own), saved or {}, color)


@pytest.fixture
def client(conn):
    return TestClient(main.app)


# --- Reading their games ---


def test_reads_the_first_moves_and_the_result_from_their_side():
    name, game = fetch.read_chesscom(samples.chesscom(), "rival")
    assert name == "Rival"
    assert game["moves"] == "f2f3 e7e5 g2g4 d8h4"
    assert (game["color"], game["outcome"], game["ended"]) == ("black", "won", "checkmate")
    assert (game["rating"], game["rival_rating"]) == (1510, 1500)

    name, game = fetch.read_lichess(samples.lichess(), "me")
    assert (name, game["moves"], game["outcome"]) == ("Me", "f2f3 e7e5 g2g4 d8h4", "lost")
    assert (game["time_class"], game["ended"]) == ("bullet", "checkmate")


def test_reads_castling_promotion_and_draws():
    pgn = ('[White "Me"]\n[Black "Rival"]\n\n1. e4 {[%clk 0:01:00]} 1... e5 2. Nf3 Nc6 3. Bc4 Bc5 '
           "4. O-O Nf6 1/2-1/2\n")
    sides = {"white": {"username": "Me", "result": "agreed"},
             "black": {"username": "Rival", "result": "agreed"}}
    _, game = fetch.read_chesscom(samples.chesscom(pgn=pgn, **sides), "me")
    assert game["moves"].split()[-2:] == ["e1g1", "g8f6"]
    assert (game["outcome"], game["ended"]) == ("draw", "agreement")


@pytest.mark.parametrize("data", [
    samples.chesscom(rules="chess960"),
    samples.chesscom(pgn=""),
    samples.chesscom(pgn='[SetUp "1"]\n[FEN "8/8/8/8/8/8/K7/7k w - - 0 1"]\n\n1. Ka3 1-0'),
])
def test_skips_what_is_not_a_normal_game(data):
    with pytest.raises(SkipGame):
        fetch.read_chesscom(data, "rival")


def chesscom_page(now, *kinds):
    return FakeResponse({"games": [
        samples.chesscom(time_class=kind, end_time=int((now - timedelta(minutes=number)).timestamp()))
        for number, kind in enumerate(kinds)
    ]})


def events(client, **body):
    response = client.post("/api/opponents", json={"site": "chess.com", "username": "Rival", **body})
    return [json.loads(line) for line in response.text.splitlines()]


def test_many_bullet_games_leave_room_for_rapid(web, client, monkeypatch):  # noqa: F811
    pages, calls = web
    monkeypatch.setattr(fetch, "MOST", 2)
    now = datetime.now(timezone.utc)
    months = [f"{now:%Y/%m}", "2015/01"]
    pages["archives"] = FakeResponse({"archives": [f"https://x/games/{month}" for month in months]})
    pages[months[0]] = chesscom_page(now, "bullet", "bullet", "bullet", "daily", "rapid")
    assert events(client)[-1]["type"] == "done"
    row = client.get("/api/opponents").json()[0]
    assert (row["name"], row["username"], row["games"]) == ("Rival", "rival", 3)
    assert not any("2015" in url for url, _ in calls)  # older than a year


def test_lichess_is_asked_for_each_type_with_a_limit(web, client):  # noqa: F811
    pages, calls = web
    line = json.dumps(samples.lichess()).encode()
    empty = FakeResponse()
    pages["user/me"] = [empty, empty, FakeResponse(lines=[line, b""]), empty]
    assert events(client, site="lichess", username="Me")[-1]["type"] == "done"
    assert [options["params"]["perfType"] for _, options in calls] == [
        "blitz", "rapid", "ultraBullet,bullet", "classical"]
    assert all(options["params"]["max"] == fetch.MOST for _, options in calls)


def test_a_failed_update_keeps_the_games_from_last_time(web, client, conn):  # noqa: F811
    pages, _ = web
    fetch.save(conn, USER_A, "chess.com", "rival", "Rival", theirs("e4 e5"))
    pages["archives"] = FakeResponse(status=404)
    assert events(client) == [{"type": "error", "message": "No player with that name on Chess.com."}]
    pages["archives"] = FakeResponse({"archives": []})
    assert "no games from the last year" in events(client)[-1]["message"]
    assert client.get("/api/opponents").json()[0]["games"] == 1


# --- What to get ready ---


def test_follows_my_moves_and_their_replies_to_where_i_have_no_answer():
    games = theirs("e4 c5 Nf3 d6 d4", 6) + theirs("e4 c5 Nf3 Nc6 d4", 3) + theirs("d4 d5", 20)
    saved = {after(""): "e2e4", after("e4 c5"): "g1f3", after("e4 c5 Nf3 d6"): "d2d4"}
    found = prepare(games, saved)
    # Their 20 games against 1. d4 don't matter, since I play 1. e4.
    assert lines(found["prepare"]) == [" ".join(uci("e4 c5 Nf3 Nc6"))]
    assert found["prepare"][0]["chance"] == pytest.approx(9 / 10 * 3 / 10)
    assert found["likely"] == {"line": uci("e4 c5 Nf3 d6"), "games": 6}


def test_a_position_met_by_two_ways_is_listed_once():
    games = theirs("d4 Nf6 c4 e6 Nc3", 5) + theirs("d4 e6 c4 Nf6 Nc3", 5)
    saved = {after(at): move for at, move in
             [("", "d2d4"), ("d4 Nf6", "c2c4"), ("d4 e6", "c2c4")]}
    (row,) = prepare(games, saved)["prepare"]
    # Half their games each way, a bit less for moves they haven't shown.
    assert row["chance"] == pytest.approx(2 * 5 / 11 * 5 / 6)


def test_too_few_games_say_nothing():
    found = prepare(theirs("e4 c5", 2), {after(""): "e2e4"})
    assert found["prepare"] == [] and found["likely"] is None


def test_as_black_it_starts_with_their_first_move():
    found = prepare(theirs("d4 d5", 5, color="white"), color="black")
    assert lines(found["prepare"]) == ["d2d4"]


# --- What stands out ---


def visits(games):
    return visits_to(with_moves(games))


def test_a_new_move_is_noticed_once():
    games = theirs("e4 e5 Nf3 Nc6", 9) + theirs("e4 c5 Nf3 d6", 41)
    (row,) = changes(visits(games), "white")
    assert row["line"] == uci("e4 e5")
    assert (row["times"], row["before"], row["older"]) == (9, 0, 40)


def test_playing_another_game_type_more_is_not_a_change():
    games = theirs("e4 e5", 15, time_class="bullet") + theirs("e4 c5", 40)
    assert changes(visits(games), "white") == []


def test_chance_of_a_change():
    assert _by_luck(0, 5, 10, 10) == pytest.approx(1)
    assert _by_luck(1, 0, 10, 10) == pytest.approx(0.5)
    assert _by_luck(10, 0, 10, 10) == pytest.approx(1 / 184756)


def test_results_only_stand_out_when_the_ratings_do_not_explain_them():
    def marks(games):
        return {row["name"]: row["stands_out"] for row in openings(visits(games))}

    lost = theirs("e4 c5 Nf3", 20, outcome="lost")
    assert marks(lost)["Sicilian Defense"] == "worse"
    assert marks(theirs("e4 c5 Nf3", 19, outcome="lost"))["Sicilian Defense"] is None
    stronger = [game | {"rival_rating": 2300} for game in lost]
    assert marks(stronger)["Sicilian Defense"] is None


# --- The page's data ---


def test_combines_their_games_with_mine(conn, client):
    for _ in range(3):
        add(conn, "1. e4 c5 2. Nf3 d6 3. d4")
    opponent = fetch.save(conn, USER_A, "chess.com", "rival", "Rival",
                          theirs("e4 c5 Nc3", 4) + theirs("e4 e5", 2, time_class="rapid"))
    found = client.get(f"/api/opponents/{opponent}?color=white").json()
    assert found["total"] == 6 and found["time_classes"] == ["blitz", "rapid"]
    here = found["positions"][after("e4 c5")]
    assert here["mine"]["games"] == 3 and here["games"] == 4
    assert {move["san"]: (move["games"], move["mine"]) for move in here["moves"]} == {
        "Nc3": (4, 0), "Nf3": (0, 3)}
    rapid = client.get(f"/api/opponents/{opponent}?color=white&time_class=rapid").json()
    assert rapid["total"] == 2
    assert client.get(f"/api/opponents/{opponent}?color=black").json()["total"] == 0


def test_their_games_stay_apart_from_mine(conn, client):
    fetch.save(conn, USER_A, "chess.com", "rival", "Rival", theirs("e4 c5", 30))
    assert client.get("/api/games").json()["all_games"] == 0
    assert client.get("/api/openings?color=black").json()["all_games"] == 0
    assert conn.execute("select count(*) as n from public.games").fetchone()["n"] == 0


def test_another_users_opponent_is_out_of_reach(conn, client):
    opponent = fetch.save(conn, USER_B, "chess.com", "rival", "Rival", theirs("e4 c5"))
    assert client.get("/api/opponents").json() == []
    assert client.get(f"/api/opponents/{opponent}?color=white").status_code == 404
    client.post(f"/api/opponents/{opponent}/remove", json={})
    assert conn.execute("select count(*) as n from public.opponents").fetchone()["n"] == 1


def test_removing_an_opponent(conn, client):
    opponent = fetch.save(conn, USER_A, "chess.com", "rival", "Rival", theirs("e4 c5"))
    assert client.post(f"/api/opponents/{opponent}/remove", json={}).status_code == 204
    assert client.get("/api/opponents").json() == []


def test_lists_my_games_against_them(conn, client):
    game = add(conn, "1. e4 c5")
    add(conn, "1. d4 d5")
    conn.execute("update public.games set black = 'RIVAL' where id = %s", (game,))
    opponent = fetch.save(conn, USER_A, "chess.com", "rival", "Rival", theirs("e4 c5"))
    namesake = fetch.save(conn, USER_A, "lichess", "rival", "Rival", theirs("e4 c5"))
    met = client.get(f"/api/opponents/{opponent}?color=black").json()["met"]
    assert [(row["id"], row["color"], row["outcome"]) for row in met] == [(game, "white", "won")]
    assert client.get(f"/api/opponents/{namesake}?color=black").json()["met"] == []
