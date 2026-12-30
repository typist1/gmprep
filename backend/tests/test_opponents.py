import json
import time
from datetime import datetime, timedelta, timezone

import chess
import chess.engine
import pytest
from fastapi.testclient import TestClient

from app import main
from app.features.openings import visits_to
from app.features.opponents import check, fetch, fetching, players
from app.features.opponents.prep import _by_luck, changes, openings, report, with_moves
from app.sites.parse import SkipGame

from . import samples
from .conftest import USER_A, USER_B
from .test_evaluation import FakeEngine
from .test_sites import FakeResponse, web  # noqa: F401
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


def events(site="chess.com", username="Rival"):
    return list(fetch.run_fetch(USER_A, site, username))


def everyone(client):
    return client.get("/api/opponents").json()["opponents"]


def test_many_bullet_games_leave_room_for_rapid(web, client, monkeypatch):  # noqa: F811
    pages, calls = web
    monkeypatch.setattr(fetch, "MOST", 2)
    now = datetime.now(timezone.utc)
    months = [f"{now:%Y/%m}", "2015/01"]
    pages["archives"] = FakeResponse({"archives": [f"https://x/games/{month}" for month in months]})
    pages[months[0]] = chesscom_page(now, "bullet", "bullet", "bullet", "daily", "rapid")
    assert events()[-1]["type"] == "done"
    row = everyone(client)[0]
    assert (row["name"], row["username"], row["games"]) == ("Rival", "rival", 3)
    assert not any("2015" in url for url, _ in calls)  # older than a year


def test_lichess_is_asked_for_each_type_with_a_limit(web, conn):  # noqa: F811
    pages, calls = web
    line = json.dumps(samples.lichess()).encode()
    empty = FakeResponse()
    pages["user/me"] = [empty, empty, FakeResponse(lines=[line, b""]), empty]
    assert events("lichess", "Me")[-1]["type"] == "done"
    assert [options["params"]["perfType"] for _, options in calls] == [
        "blitz", "rapid", "ultraBullet,bullet", "classical"]
    assert all(options["params"]["max"] == fetch.MOST for _, options in calls)


def test_a_failed_update_keeps_the_games_from_last_time(web, client, conn):  # noqa: F811
    pages, _ = web
    fetch.save(conn, USER_A, "chess.com", "rival", "Rival", theirs("e4 e5"))
    pages["archives"] = FakeResponse(status=404)
    assert events() == [{"type": "error", "message": "No player with that name on Chess.com."}]
    pages["archives"] = FakeResponse({"archives": []})
    assert "no games from the last year" in events()[-1]["message"]
    assert everyone(client)[0]["games"] == 1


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
        return {row["name"]: row["stands_out"] for row in openings(visits(games), {})}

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
    assert everyone(client) == []
    assert client.get(f"/api/opponents/{opponent}?color=white").status_code == 404
    client.post(f"/api/opponents/{opponent}/remove", json={})
    assert conn.execute("select count(*) as n from public.opponents").fetchone()["n"] == 1


def test_removing_an_opponent(conn, client):
    opponent = fetch.save(conn, USER_A, "chess.com", "rival", "Rival", theirs("e4 c5"))
    assert client.post(f"/api/opponents/{opponent}/remove", json={}).status_code == 204
    assert everyone(client) == []


def test_lists_my_games_against_them(conn, client):
    game = add(conn, "1. e4 c5")
    add(conn, "1. d4 d5")
    conn.execute("update public.games set black = 'RIVAL' where id = %s", (game,))
    opponent = fetch.save(conn, USER_A, "chess.com", "rival", "Rival", theirs("e4 c5"))
    namesake = fetch.save(conn, USER_A, "lichess", "rival", "Rival", theirs("e4 c5"))
    met = client.get(f"/api/opponents/{opponent}?color=black").json()["met"]
    assert [(row["id"], row["color"], row["outcome"]) for row in met] == [(game, "white", "won")]
    assert client.get(f"/api/opponents/{namesake}?color=black").json()["met"] == []


# --- Getting games goes on without the page ---


def wait_until(client, ready):
    for _ in range(100):
        found = client.get("/api/opponents").json()
        if ready(found):
            return found
        time.sleep(0.05)
    raise AssertionError(found)


def test_games_come_in_without_the_page(web, client):  # noqa: F811
    pages, _ = web
    now = datetime.now(timezone.utc)
    pages["archives"] = FakeResponse({"archives": [f"https://x/games/{now:%Y/%m}"]})
    pages[f"{now:%Y/%m}"] = chesscom_page(now, "blitz", "rapid")
    body = {"site": "chess.com", "username": " Rival "}
    assert client.post("/api/opponents", json=body).status_code == 202
    found = wait_until(client, lambda now: not now["fetching"])
    assert (found["opponents"][0]["games"], found["opponents"][0]["checked"]) == (2, 0)


def test_a_failed_one_says_why_until_it_is_seen(web, client):  # noqa: F811
    web[0]["archives"] = FakeResponse(status=404)
    client.post("/api/opponents", json={"site": "chess.com", "username": "nobody"})
    found = wait_until(client, lambda now: now["fetching"] and now["fetching"][0]["error"])
    (failed,) = found["fetching"]
    assert failed["error"] == "No player with that name on Chess.com." and "user_id" not in failed
    assert fetching.of(USER_B) == []
    client.post(f"/api/opponents/fetching/{failed['id']}/forget", json={})
    assert client.get("/api/opponents").json()["fetching"] == []


def test_a_name_that_cannot_exist(client):
    body = {"site": "chess.com", "username": "../stats"}
    assert client.post("/api/opponents", json=body).status_code == 422
    assert client.get("/api/players?username=a/b").status_code == 422


def test_progress_only_goes_forward():
    one = fetching.Fetching(1, USER_A, "lichess", "rival")
    fetching.follow(one, iter([{"type": "progress", "games": 5, "part": 0.4},
                               {"type": "notice", "message": "Waiting"}]))
    assert (one.games, one.part, one.message) == (5, 0.4, "Waiting")
    fetching.follow(one, iter([{"type": "progress", "games": 9, "part": 0.3}]))
    assert (one.games, one.part, one.message) == (9, 0.4, None)


# --- Who has a name ---


@pytest.fixture
def sites_answer(monkeypatch):
    answers, calls = {}, []

    def ask(method, url, **options):
        calls.append(url)
        return next(answer for ending, answer in answers.items() if url.endswith(ending))

    monkeypatch.setattr(players.requests, "request", ask)
    monkeypatch.setattr(players, "_kept", {})
    return answers, calls


def test_shows_who_has_a_name_on_both_sites(sites_answer, client):
    answers, calls = sites_answer
    answers["player/rival"] = FakeResponse({
        "url": "https://www.chess.com/member/RiVal", "title": "FM", "status": "basic",
        "avatar": "https://images.chesscomfiles.com/a.png", "last_online": 1700000000})
    answers["rival/stats"] = FakeResponse({"chess_blitz": {"last": {"rating": 2100}}})
    answers["autocomplete"] = FakeResponse(["rival", "rival2", "rivalclosed"])
    answers["api/users"] = FakeResponse([
        {"id": "rival2", "username": "Rival2", "perfs": {}},
        {"id": "rivalclosed", "username": "RivalClosed", "disabled": True},
        {"id": "rival", "username": "Rival", "perfs": {"rapid": {"games": 3, "rating": 1700},
                                                      "blitz": {"games": 0, "rating": 1500}}}])
    chesscom, lichess = client.get("/api/players?username=Rival").json()
    (player,) = chesscom["players"]
    assert (player["name"], player["title"], player["ratings"]) == ("RiVal", "FM", {"blitz": 2100})
    assert player["picture"] == "https://images.chesscomfiles.com/a.png"
    # The exact name is first, and only types they really played have a rating.
    assert [(one["name"], one["ratings"]) for one in lichess["players"]] == [
        ("Rival", {"rapid": 1700}), ("Rival2", {})]
    asked = len(calls)
    client.get("/api/players?username=rival")
    assert len(calls) == asked  # still known


def test_one_site_can_fail_without_the_other(sites_answer, client):
    answers, _ = sites_answer
    answers["player/rival"] = FakeResponse(status=404)
    answers["autocomplete"] = FakeResponse(status=429)
    chesscom, lichess = client.get("/api/players?username=rival").json()
    assert chesscom == {"site": "chess.com", "players": [], "error": None}
    assert "slow down" in lichess["error"]


def test_pictures_only_come_from_the_site(sites_answer):
    answers, _ = sites_answer
    answers["player/rival"] = FakeResponse({"avatar": "https://elsewhere.example/a.png"})
    answers["rival/stats"] = FakeResponse(status=404)
    (player,) = players.from_chesscom("rival")
    assert player["picture"] is None and player["name"] == "rival"


# --- Their bad moves ---

F6 = "e4 e5 Nf3 f6"  # Damiano's Defense


class ByPosition(FakeEngine):
    """Scores positions whatever their move counters say."""

    def _score(self, board):
        cp = self.scores.get(board.epd(), self.cp)
        return chess.engine.PovScore(chess.engine.Cp(cp), chess.WHITE)

    def looked_at(self, line):
        return any(fen.startswith(f"{after(line)} ") for fen in self.asked)


def engine_that_dislikes(*lines, cp=400):
    return ByPosition(cp=0, scores={after(line): cp for line in lines})


def checked(games, engine=None):
    games = [dict(game, url=f"https://x/{at}") for at, game in enumerate(games)]
    list(check.check(engine or engine_that_dislikes(F6), games, (3, 5)))
    return games


def test_a_repeated_bad_move_is_found_once_and_counts_in_every_game():
    games = checked(theirs(F6 + " Nxe5", 3) + theirs("e4 e5 Nf3 Nc6", 1))
    assert [game["checked"] for game in games] == ["all"] * 4
    (row,) = [row for game in games for row in game.get("bad", [])]
    assert (row["move"], row["label"], row["depth"]) == ("f7f6", "blunder", 5)
    found = prepare(games, {after(""): "e2e4", after("e4 e5"): "g1f3"})
    (exploit,) = found["exploits"]
    assert exploit["line"] == uci(F6)
    assert (exploit["times"], exploit["games"], exploit["other_plan"]) == (3, 4, None)
    assert exploit["chance"] == pytest.approx(4 / 5 * 3 / 5) and exploit["fits"]
    assert found["after_mistake"][after(F6)]["punish"]
    assert (found["tactics"]["checked"], found["tactics"]["with_mistake"]) == (4, 3)
    assert found["tactics"]["mistakes"] == [
        {"line": uci(F6), "label": "blunder", "name": "King's Knight Opening"}]


def test_says_when_i_would_have_to_play_something_else():
    games = checked(theirs(F6, 3))
    (exploit,) = prepare(games, {after(""): "e2e4", after("e4 e5"): "f1c4"})["exploits"]
    assert exploit["other_plan"] == {"ply": 3, "san": "Nf3"} and not exploit["fits"]
    # Without a move of mine there, nothing says that it fits.
    (exploit,) = prepare(games, {after(""): "e2e4"})["exploits"]
    assert exploit["other_plan"] is None and not exploit["fits"]


def test_my_side_of_their_games_is_never_judged():
    # The bad move is White's here, and they had Black.
    games = checked(theirs("f3 e5", 2), engine_that_dislikes("f3", "f3 e5", cp=-400))
    assert not any(game.get("bad") for game in games)


def test_a_move_played_once_is_no_exploit_but_shows_on_the_board():
    found = prepare(checked(theirs(F6) + theirs("e4 c5")), {})
    assert found["exploits"] == []
    assert found["after_mistake"][after(F6)]["times"] == 1


def test_a_lost_position_has_no_mistakes():
    # Every one of their positions is lost already.
    engine = ByPosition(cp=900, scores={after(F6): 2500})
    assert not any(game.get("bad") for game in checked(theirs(F6, 2), engine))


def test_old_games_only_get_their_repeated_moves_checked(monkeypatch):
    monkeypatch.setattr(check, "SCAN", 1)
    games = checked(theirs("e4 c5") + theirs(F6) + theirs("e4 e5 Nf3 Nc6"))
    assert [game["checked"] for game in games] == ["all", "repeats", "repeats"]
    assert not any(game.get("bad") for game in games)


def test_continues_where_it_stopped():
    games = checked(theirs(F6, 2))
    del games[1]["checked"]
    engine = ByPosition()
    list(check.check(engine, games, (3, 5)))
    # Known from the first game. The others were fine, which isn't kept.
    assert engine.looked_at("e4 e5") and not engine.looked_at(F6)
    assert games[1]["checked"] == "all"


def test_new_games_keep_what_was_found_before():
    old = checked(theirs(F6 + " Nxe5", 2))
    new = [{name: old[1][name] for name in old[1] if name not in ("checked", "bad")},
           dict(theirs("e4 c5")[0], url="https://x/new")]
    assert old[0]["bad"]  # and that game is gone now
    check.keep_checks(old, new)
    assert new[0]["checked"] == "all" and "checked" not in new[1]
    assert new[0]["bad"][0]["move"] == "f7f6"


def test_the_worker_checks_an_opponent(conn, client):
    opponent = fetch.save(conn, USER_A, "chess.com", "rival", "Rival", theirs(F6, 2))
    waiting = check.next_to_check(conn)
    assert check.run(conn, engine_that_dislikes(F6), waiting, (3, 5))
    assert everyone(client)[0]["checked"] == 2 and check.next_to_check(conn) is None
    found = client.get(f"/api/opponents/{opponent}?color=white").json()
    assert found["opponent"]["checked"] == 2 and len(found["exploits"]) == 1


def test_a_check_never_overwrites_newer_games(conn):
    fetch.save(conn, USER_A, "chess.com", "rival", "Rival", theirs(F6, 2))
    waiting = check.next_to_check(conn)
    fetch.save(conn, USER_A, "chess.com", "rival", "Rival", theirs("d4 d5", 3))
    assert not check.run(conn, FakeEngine(), waiting, (3, 5))
    assert len(check.next_to_check(conn)["games"]) == 3


def test_a_check_that_breaks_is_not_tried_forever(conn):
    from app import worker

    fetch.save(conn, USER_A, "chess.com", "rival", "Rival", theirs(F6, 2))
    assert worker.check_opponent(conn, None, (3, 5)) is True
    assert worker.check_opponent(conn, None, (3, 5)) is False
