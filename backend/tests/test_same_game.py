"""One game that comes in twice, pasted and by username."""

import pytest

from app.features.importing import accounts, pasted, saving
from app.sites import chesscom
from app.sites.parse import parse_pasted

from . import samples
from .conftest import USER_A, USER_B

HEADERS = ('[White "Me"]\n[Black "Rival"]\n[Result "0-1"]\n[Date "2024.01.01"]\n'
           '[TimeControl "60+1"]\n')
MOVES = "\n1. f3 e5 2. g4 Qh4# 0-1"
SHARED = HEADERS + '[Link "https://www.chess.com/game/111"]\n' + MOVES  # from the Share window


def paste(conn, pgn, user=USER_A):
    return pasted.import_pasted(conn, user, [(pgn, "white")])["saved"]


def from_site(conn, user=USER_A, **changes):
    account = accounts.get_or_create_account(conn, user, "chess.com", "me", {"bullet"})
    game = chesscom.to_game(samples.chesscom(**changes), "me")
    return saving.save_game(conn, user, game, "white", account)


def games(conn):
    return conn.execute("select * from public.games order by id").fetchall()


def clocks(conn):
    rows = conn.execute("select clock_seconds from public.moves order by game_id, ply")
    return [row["clock_seconds"] for row in rows]


@pytest.mark.parametrize("pgn", [
    SHARED, HEADERS + MOVES, HEADERS + '[Link "https://www.chess.com/analysis/xyz"]\n' + MOVES,
])
def test_the_site_completes_a_pasted_game(conn, pgn):
    assert paste(conn, pgn) == 1 and set(clocks(conn)) == {None}
    before = conn.execute("select array_agg(id order by id) as ids from public.moves").fetchone()
    conn.execute("insert into public.notes (user_id, game_id, ply, text) select %s, id, 1, 'mine'"
                 " from public.games", (USER_A,))
    assert saving.saved_urls(conn, USER_A) == set()  # so an import looks at it
    assert from_site(conn) is False
    [game] = games(conn)
    assert (game["source"], game["url"]) == ("chess.com", "https://www.chess.com/game/live/111")
    assert game["opening_name"] == "Barnes Opening Kings Pawn" and game["date_played"].hour
    assert clocks(conn) == [61, 59.5, 50, 58]
    # The moves are the same rows, so what belongs to them is still there.
    assert conn.execute(
        "select array_agg(id order by id) as ids from public.moves"
    ).fetchone() == before
    assert conn.execute("select text from public.notes").fetchone()["text"] == "mine"
    assert saving.saved_urls(conn, USER_A) == {game["url"]}


@pytest.mark.parametrize("pgn", [SHARED, HEADERS + MOVES])
def test_pasting_a_game_from_the_site_changes_nothing(conn, pgn):
    from_site(conn)
    before = games(conn)
    assert paste(conn, pgn) == 0
    assert games(conn) == before and clocks(conn) == [61, 59.5, 50, 58]


def test_pasting_again_with_timestamps(conn):
    paste(conn, SHARED)
    timed = SHARED.replace("1. f3", "1. f3 {[%clk 0:01:01]}")
    assert paste(conn, timed) == 0 and clocks(conn) == [61, None, None, None]


@pytest.mark.parametrize(("old", "new"), [
    ('"Rival"', '"Another"'), ("2024.01.01", "2024.01.09"), ("1. f3", "1. f4"),
])
def test_other_games_stay_apart(conn, old, new):
    paste(conn, (HEADERS + MOVES).replace(old, new))
    assert from_site(conn) is True and len(games(conn)) == 2


def test_the_same_moves_twice_on_the_site_are_two_games(conn):
    assert from_site(conn) and from_site(conn, url="https://www.chess.com/game/live/112")
    assert len(games(conn)) == 2


def test_changed_moves_under_the_same_link_are_left_alone(conn):
    paste(conn, SHARED.replace("2. g4 Qh4# 0-1", "0-1"))
    assert from_site(conn) is False
    [game] = games(conn)
    assert game["ply_count"] == 2 and clocks(conn) == [None, None]


def test_another_users_link_is_not_taken(conn):
    from_site(conn, USER_B)
    paste(conn, HEADERS + MOVES)
    assert from_site(conn) is False
    assert [game["url"] for game in games(conn)] == ["https://www.chess.com/game/live/111", None]
    assert clocks(conn) == [61, 59.5, 50, 58] * 2


def test_the_preview_says_if_clocks_are_missing(conn):
    timed = SHARED.replace("1. f3", "1. f3 {[%clk 0:01:01]}")
    daily = SHARED.replace("60+1", "1/86400")
    found = pasted.preview(conn, USER_A, "\n\n".join([SHARED, timed, daily]))
    assert [game["no_clocks"] for game in found] == [True, False, False]


def test_short_links_of_daily_games():
    assert parse_pasted(SHARED.replace("60+1", "1/86400")).url.endswith("/game/daily/111")
