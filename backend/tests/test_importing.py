"""Importing many games: they are saved in groups, and nothing that arrived is lost."""

import pytest
from fastapi.testclient import TestClient

from app import main
from app.features import games
from app.features.importing import by_username
from app.sites import chesscom
from app.sites.common import Filters, ImportFailed, Notice, PlayerFound, Skipped

from . import samples
from .conftest import USER_A

EVERYTHING = Filters({"bullet"})


def game(number):
    url = f"https://www.chess.com/game/live/{number}"
    return chesscom.to_game(samples.chesscom(url=url), "me")


@pytest.fixture
def site(conn, monkeypatch):
    """Put what the site sends in the list. An exception in it is raised."""
    items, asked = [], []

    def fetch(_username, filters):
        asked.append(filters)
        yield PlayerFound()
        for item in items:
            if isinstance(item, Exception):
                raise item
            yield item

    monkeypatch.setitem(by_username.FETCHERS, "chess.com", fetch)
    monkeypatch.setattr(by_username, "GROUP", 3)
    return items, asked


def run(**more):
    return list(by_username.run_import(USER_A, "chess.com", "me", EVERYTHING, **more))


def count(conn):
    return games.list_games(conn, USER_A, 50, 0)["total"]


def test_all_games(conn, site):
    items, asked = site
    items += [*map(game, range(4)), Skipped("variant"), *map(game, range(4, 8))]
    body = {"site": "chess.com", "username": "Me", "mode": "all", "time_classes": ["bullet"]}
    response = TestClient(main.app).post("/api/import", json=body)
    assert '"type": "done", "saved": 8, "already_had": 0, "skipped": {"variant": 1}' in response.text
    assert asked == [EVERYTHING]
    assert conn.execute("select count(*) as n from public.moves").fetchone()["n"] == 8 * 4
    last = run()[-1]  # again: nothing new
    assert (last["saved"], last["already_had"]) == (0, 8)


def test_a_group_with_games_that_are_there_already(conn, site):
    site[0].append(game(1))
    run()
    conn.execute("update public.user_games set account_id = null")  # as if it was pasted
    site[0][:] = [game(0), game(1), game(1), game(2)]
    last = run()[-1]
    assert (last["saved"], last["already_had"], count(conn)) == (2, 2, 3)


@pytest.mark.parametrize("stop", [ImportFailed("gone"), Notice("slow down")])
def test_what_arrived_before_a_stop_is_saved(conn, site, stop):
    site[0].extend([*map(game, range(5)), stop])
    event = next(e for e in run() if e["type"] in ("error", "notice"))
    assert event["saved"] == 5 == count(conn)


def test_closing_the_page_keeps_what_arrived(conn, site):
    site[0].extend(map(game, range(9)))
    events = by_username.run_import(USER_A, "chess.com", "me", EVERYTHING)
    for _ in range(6):  # the player and 5 games
        next(events)
    events.close()
    assert count(conn) == 5
    assert run()[-1]["saved"] == 4


def test_most_is_exact(conn, site):
    site[0].extend(map(game, range(9)))
    last = run(most=4)[-1]
    assert (last["saved"], last["more"], count(conn)) == (4, True, 4)
