"""Answers have the shape in Lichess's API reference. Nothing here reaches Lichess."""

import chess
import pytest
from fastapi.testclient import TestClient

from app import main
from app.features import explorer
from app.features.explorer import Group, rating_groups, read, similar_to
from app.features.repertoire import lines

from .conftest import USER_A, USER_B
from .test_sites import FakeResponse
from .test_openings import add, after
from .test_repertoire import book, uci

START = after("")


def answer(line, played, others=0):
    """Lichess's answer after `line`: `played` maps a move to its White, drawn and Black games."""
    board = chess.Board()
    for san in line.split():
        board.push_san(san)
    moves = [
        {
            "uci": board.parse_san(san).uci(), "san": san, "averageRating": 2100, "game": None,
            "opening": None, "white": white, "draws": draws, "black": black,
        }
        for san, (white, draws, black) in played.items()
    ]
    totals = {name: sum(move[name] for move in moves) for name in ("white", "draws", "black")}
    totals["white"] += others
    return {**totals, "moves": moves, "topGames": [], "recentGames": [], "opening": None}


@pytest.fixture
def web(monkeypatch):
    """Answers by position. Anything else is a position without games."""
    pages, calls = {}, []

    def get(url, params, headers, timeout):
        calls.append((url.rsplit("/", 1)[1], params, headers))
        page = pages.get(params["fen"].removesuffix(" 0 1"))
        return page or FakeResponse(answer("", {}))

    monkeypatch.setattr(explorer.requests, "get", get)
    monkeypatch.setattr(explorer.time, "sleep", lambda _: None)
    monkeypatch.setattr(explorer, "lichess", explorer.Lichess())
    monkeypatch.delenv("LICHESS_TOKEN", raising=False)
    return pages, calls


@pytest.fixture
def client(conn):
    return TestClient(main.app)


def look(client, position=START, players="masters", **more):
    return client.get("/api/explorer", params={"position": position, "players": players, **more})


# --- Reading an answer ---


def test_reads_castling_both_ways():
    line = "e4 e5 Nf3 Nc6 Bb5 Nf6"
    for written in ("e1g1", "e1h1"):
        data = answer(line, {"O-O": (5, 3, 2)}, others=10)
        data["moves"][0]["uci"] = written
        assert read(after(line), data) == {
            "games": 20,
            "moves": [{"uci": "e1g1", "san": "O-O", "white": 5, "draw": 3, "black": 2}],
        }


def test_an_answer_for_another_position_is_refused(web, client):
    web[0][START] = FakeResponse(answer("e4", {"e5": (1, 1, 1)}))
    response = look(client)
    assert response.status_code == 503 and "can't read" in response.json()["detail"]


# --- Who counts as similar ---


@pytest.mark.parametrize("rating, source, expected", [
    (2092, "chess.com", (2000, 2200)),
    (2092, "lichess", (1800, 2000)),
    (2150, "lichess", (2000, 2200)),
    (2100, "lichess", (2000, 2200)),
    (1050, "lichess", (0, 1000)),
    (50, "lichess", (0,)),
    (2900, "chess.com", (2500,)),
])
def test_rating_groups(rating, source, expected):
    assert rating_groups(rating, source) == expected


def test_similar_players_use_one_game_type():
    def games(kind, rating, times):
        return [{"time_class": kind, "source": "chess.com", "rating": rating}] * times

    group = similar_to(games("rapid", 1500, 4) + games("blitz", 2100, 5))
    assert group == Group(("blitz",), (2000, 2200))
    assert group.key == "blitz 2000,2200" and group.name == "Lichess blitz, rated 2000 to 2499"
    assert similar_to(games("daily", 2600, 1)).name == "Lichess correspondence, rated 2500 and up"
    assert similar_to([]).name == "Lichess blitz and rapid, all ratings"


def test_ratings_come_from_my_side_and_my_games(conn):
    for user, white, black in ((USER_A, 1210, 2400), (USER_B, 2500, 2500)):
        game = add(conn, "1. e4 e5", user=user)
        conn.execute(
            "update public.games set white_rating = %s, black_rating = %s where id = %s",
            (white, black, game),
        )
    assert explorer.group_of(conn, USER_A, "similar").ratings == (1200, 1400)
    assert explorer.group_of(conn, USER_A, "similar", "rapid") == Group(("rapid",))
    assert explorer.group_of(conn, USER_A, "masters") == explorer.MASTERS


# --- Asking Lichess ---


def test_masters_need_no_token_and_are_asked_once(web, client):
    pages, calls = web
    pages[START] = FakeResponse(answer("", {"e4": (30, 40, 30)}))
    first = look(client)
    assert first.json()["who"] == "Master games" and first.json()["games"] == 100
    assert look(client).json() == first.json()
    [(path, params, headers)] = calls
    assert path == "masters" and "Authorization" not in headers and "speeds" not in params


def test_similar_players_need_a_token(web, client, monkeypatch):
    response = look(client, players="similar")
    assert response.status_code == 503 and response.json()["detail"] == explorer.NEEDS_TOKEN
    assert web[1] == []  # not even asked
    monkeypatch.setenv("LICHESS_TOKEN", " lip_abc ")
    assert look(client, players="similar", time_class="daily").status_code == 200
    [(path, params, headers)] = web[1]
    assert path == "lichess" and params["speeds"] == "correspondence"
    assert headers["Authorization"] == "Bearer lip_abc"


def test_a_refused_token_says_so_without_showing_it(web, client, monkeypatch):
    web[0][START] = FakeResponse(status=401)
    monkeypatch.setenv("LICHESS_TOKEN", "lip_abc")
    assert look(client, players="similar").json()["detail"] == explorer.BAD_TOKEN
    monkeypatch.setenv("LICHESS_TOKEN", "lip abc")  # can't be one, so it isn't sent
    assert look(client, players="similar").json()["detail"] == explorer.BAD_TOKEN
    assert len(web[1]) == 1


def test_stops_asking_after_too_many_requests(web, client):
    web[0][START] = FakeResponse(status=429)
    assert "slow down" in look(client).json()["detail"]
    assert "slow down" in look(client, after("e4")).json()["detail"]
    assert len(web[1]) == 1


def test_old_answers_are_renewed_or_kept_when_that_fails(web, client, conn):
    web[0][START] = FakeResponse(answer("", {"e4": (30, 40, 30)}))
    look(client)
    conn.execute("update public.explorer_positions set fetched_at = now() - interval '31 days'")
    web[0][START] = FakeResponse(status=500)
    assert look(client).json()["games"] == 100
    web[0][START] = FakeResponse(answer("", {"e4": (60, 80, 60)}))
    assert look(client).json()["games"] == 200
    look(client)
    assert len(web[1]) == 3


def test_refuses_what_is_not_a_position(web, client):
    for position in ("nonsense", "8/8/8/8/8/8/8/8 w - -", START + " 0 1"):
        assert look(client, position).status_code == 422
    assert web[1] == []


# --- Replies to get ready for ---


def unmet(client, **more):
    params = {"color": "white", "players": "masters", **more}
    return client.get("/api/explorer/unmet", params=params).json()


def test_common_replies_without_an_answer(web, client, conn):
    lines.save(conn, USER_A, book("e4 e5 Nf3 Nc6 Bb5", "e4 c5 Nf3"))
    for _ in range(2):
        add(conn, "1. e4 e6 2. d4")  # met twice, so it's in the list from the games
    add(conn, "1. e4 c6 2. d4")
    pages = web[0]
    pages[after("e4")] = FakeResponse(answer("e4", {
        "e5": (400, 0, 0), "c5": (300, 0, 0), "e6": (100, 0, 0), "c6": (100, 0, 0),
        "d6": (50, 0, 0), "a6": (1, 0, 0),
    }, others=49))
    pages[after("e4 e5 Nf3")] = FakeResponse(answer("e4 e5 Nf3", {
        "Nc6": (75, 0, 0), "Nf6": (24, 0, 0), "h5": (1, 0, 0),
    }))
    pages[after("e4 e5 Nf3 Nc6 Bb5")] = FakeResponse(answer("e4 e5 Nf3 Nc6 Bb5", {"a6": (99, 0, 0)}))

    first = unmet(client)
    assert (first["replies"], first["missing"]) == ([], [after("e4")])
    asked = []
    while missing := unmet(client)["missing"]:
        asked.append(missing[0])
        look(client, missing[0])
    assert len(asked) == len(set(asked)) == 4
    assert [(row["line"], row["one_in"], row["met"]) for row in unmet(client)["replies"]] == [
        (uci("e4 c6"), 10, 1),  # 1. e4 is mine, so it's certain
        (uci("e4 e5 Nf3 Nf6"), 10, 0),  # 40% times 24%
        (uci("e4 d6"), 20, 0),
    ]  # a6 is too rare, and 99 games after 3. Bb5 are too few


def test_rare_lines_are_not_looked_up(web, client, conn):
    lines.save(conn, USER_A, book("e4 a6 d4 h6 c4"))
    web[0][after("e4")] = FakeResponse(answer("e4", {"a6": (1, 0, 0)}, others=999))
    look(client, after("e4"))
    assert unmet(client)["missing"] == []


def test_old_answers_count_until_they_are_renewed(web, client, conn):
    lines.save(conn, USER_A, book("e4"))
    web[0][after("e4")] = FakeResponse(answer("e4", {"e5": (100, 0, 0)}))
    look(client, after("e4"))
    conn.execute("update public.explorer_positions set fetched_at = now() - interval '31 days'")
    found = unmet(client)
    assert len(found["replies"]) == 1 and found["missing"] == [after("e4")]


def test_black_starts_from_the_first_move(web, client, conn):
    lines.save(conn, USER_A, book("e4 c5", color="black"))
    lines.save(conn, USER_B, book("d4 d5", color="black"))
    web[0][START] = FakeResponse(answer("", {"e4": (50, 0, 0), "d4": (50, 0, 0)}))
    look(client, START)
    found = unmet(client, color="black")
    assert [row["line"] for row in found["replies"]] == [uci("d4")]
    assert found["missing"] == [after("e4 c5")]
    assert unmet(client)["missing"] == []  # nothing saved as White
