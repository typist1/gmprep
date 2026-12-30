"""Importing by itself. The sites are replaced, so nothing here uses the network."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import main
from app.features.importing import accounts, by_username, saving, syncing
from app.sites import chesscom
from app.sites.common import Filters, ImportFailed, PlayerFound

from . import samples
from .conftest import MIGRATIONS, USER_A, USER_B

NOW = datetime.now(UTC).replace(microsecond=0)


def ago(**time):
    return NOW - timedelta(**time)


class Site:
    """A pretend Chess.com. `games` are (when it ended, kind), and `asked` the filters used."""

    def __init__(self):
        self.games, self.asked, self.down = [], [], False

    def play(self, *times, kind="blitz"):
        self.games += [(time, kind) for time in times]

    def fetch(self, username, filters):
        self.asked.append(filters)
        if self.down:
            raise ImportFailed("Could not reach Chess.com. Check your connection.")
        yield PlayerFound()
        found = 0
        for ended, kind in sorted(self.games, reverse=True):
            if kind not in filters.time_classes or (filters.since and ended < filters.since):
                continue
            stamp = int(ended.timestamp())
            url = f"https://www.chess.com/game/live/{stamp}"
            yield chesscom.to_game(
                samples.chesscom(url=url, end_time=stamp, time_class=kind), "me"
            )
            found += 1
            if found == filters.count:
                return


@pytest.fixture
def site(conn, monkeypatch):
    site = Site()
    monkeypatch.setitem(by_username.FETCHERS, "chess.com", site.fetch)
    return site


def by_hand(kinds=("blitz",), user=USER_A, **filters):
    events = by_username.run_import(user, "chess.com", "me", Filters(set(kinds), **filters))
    assert list(events)[-1]["type"] == "done"


def sync(user=USER_A):
    return list(syncing.run_sync(user))[-1]


def wait(conn):
    """As if the last check was a while ago."""
    conn.execute("update public.accounts set checked_at = checked_at - interval '1 hour'")


def saved(conn, user=USER_A):
    rows = conn.execute(
        "select g.date_played from public.user_games ug join public.games g on g.id = ug.game_id"
        " where ug.user_id = %s order by 1", (user,)
    )
    return [row["date_played"] for row in rows]


def test_brings_in_only_games_since_the_first_import(conn, site):
    site.play(ago(hours=9), ago(hours=8), ago(hours=7))
    by_hand(count=2)  # the oldest is left out on purpose
    site.play(ago(hours=1))
    site.play(ago(minutes=50), kind="bullet")  # a kind they didn't pick
    assert sync() == {"type": "done", "saved": 1, "checked": 1, "behind": False, "problems": []}
    assert saved(conn) == [ago(hours=8), ago(hours=7), ago(hours=1)]


def test_a_later_import_by_hand_does_not_hide_a_gap(conn, site):
    site.play(ago(days=20))
    by_hand(count=5)
    conn.execute("update public.accounts set sync_from = %s", (ago(days=20),))
    site.play(ago(days=10), ago(hours=1))
    by_hand(count=1)  # only the newest, so the one 10 days ago is missing
    assert sync()["saved"] == 1
    assert saved(conn) == [ago(days=20), ago(days=10), ago(hours=1)]


def test_importing_only_old_games_does_not_bring_in_years(conn, site):
    site.play(ago(days=900), ago(days=400))
    by_hand(count=2)
    site.play(ago(days=100), ago(hours=1))
    assert sync()["saved"] == 1
    assert ago(days=100) not in saved(conn)


def test_a_game_shared_a_day_late_is_found(conn, site):
    site.play(ago(hours=30))
    by_hand(count=1)
    assert sync()["saved"] == 0
    site.play(ago(hours=28))
    wait(conn)
    assert sync()["saved"] == 1


def test_checks_only_when_it_is_time(conn, site):
    site.play(ago(hours=3))
    by_hand(count=1)
    site.asked.clear()
    assert [sync()["checked"], sync()["checked"]] == [1, 0]
    wait(conn)
    assert sync()["checked"] == 1
    assert len(site.asked) == 2


def test_never_two_at_once(conn, site):
    site.play(ago(hours=3))
    by_hand(count=1)
    site.play(ago(hours=2), ago(hours=1))
    first = syncing.run_sync(USER_A)
    assert next(first)["type"] == "progress"
    wait(conn)
    assert sync()["checked"] == 0  # another tab
    with by_username.import_lock(USER_B):  # someone else's import doesn't matter
        first.close()
    assert sync() | {"saved": 0} == {
        "type": "done", "saved": 0, "checked": 1, "behind": False, "problems": [],
    }
    assert len(saved(conn)) == 3  # the page was closed halfway and nothing was lost


def test_two_servers_cannot_claim_the_same_account(conn, site):
    site.play(ago(hours=3))
    by_hand(count=1)
    assert len(syncing.claim_due(conn, USER_A)) == 1
    assert syncing.claim_due(conn, USER_A) == []


def test_many_games_come_in_parts(conn, site, monkeypatch):
    monkeypatch.setattr(syncing, "MOST_AT_ONCE", 3)
    site.play(ago(days=9))
    by_hand(count=1)
    conn.execute("update public.accounts set sync_from = %s", (ago(days=9),))
    site.play(*(ago(days=day) for day in range(1, 6)))
    first = sync()
    assert (first["saved"], first["behind"]) == (3, True)
    assert saved(conn)[1:] == [ago(days=3), ago(days=2), ago(days=1)]  # newest first

    wait(conn)
    assert sync()["checked"] == 0  # still analyzing
    conn.execute("update public.games set status = 'second'")
    second = sync()
    assert (second["saved"], second["behind"]) == (2, False)
    wait(conn)
    assert sync()["checked"] == 1  # caught up, so new games don't wait for the analysis
    assert site.asked[-1].since > ago(days=3)


def test_exactly_the_most_is_not_behind(conn, site, monkeypatch):
    monkeypatch.setattr(syncing, "MOST_AT_ONCE", 2)
    site.play(ago(hours=9))
    by_hand(count=1)
    site.play(ago(hours=2), ago(hours=1))
    assert sync()["behind"] is False


def test_a_failure_is_told_and_loses_nothing(conn, site):
    site.play(ago(days=5))
    by_hand(count=1)
    conn.execute("update public.accounts set sync_from = %s", (ago(days=5),))
    site.play(ago(days=4))
    site.down = True
    failed = sync()
    assert failed["checked"] == 1
    assert failed["problems"] == [
        "Couldn't check me for new games. Could not reach Chess.com. Check your connection."
    ]
    site.down = False
    assert sync()["checked"] == 0  # not again on every visit
    wait(conn)
    assert sync()["saved"] == 1


def test_all_games_of_one_run_are_grouped(conn, site):
    site.play(ago(hours=9))
    by_hand(count=1)
    site.play(ago(hours=2), ago(hours=1))
    sync()
    rows = conn.execute("select count(*) as n from public.user_games group by imported_at order by 1")
    assert [row["n"] for row in rows] == [1, 2]


def test_settings(conn, site, monkeypatch):
    site.play(ago(hours=9))
    by_hand(["blitz", "bullet"], count=1)
    client = TestClient(main.app)
    account = client.get("/api/accounts").json()[0]
    assert account["auto_import"] and account["auto_types"] == ["blitz", "bullet"]
    by_hand(["rapid"], count=1)  # only the first import decides
    assert client.get("/api/accounts").json()[0]["auto_types"] == ["blitz", "bullet"]

    def change(**body):
        return client.post(f"/api/accounts/{account['id']}/auto", json=body).status_code

    assert change(on=True, types=["rapid"]) == 204
    site.play(ago(hours=2), kind="rapid")
    assert client.post("/api/sync").text.splitlines()[-1].startswith('{"type": "done", "saved": 1')
    assert change(on=True, types=[]) == 422
    assert change(on=False, types=["rapid"]) == 204
    wait(conn)
    assert sync()["checked"] == 0
    monkeypatch.setenv("user_id", USER_B)
    assert change(on=True, types=["rapid"]) == 404
    assert sync(USER_B)["checked"] == 0


def test_migration_goes_on_from_the_newest_saved_game(conn):
    account = accounts.get_or_create_account(conn, USER_A, "chess.com", "me", {"daily"})
    accounts.get_or_create_account(conn, USER_A, "lichess", "me", {"daily"})
    for days, kind in ((30, "blitz"), (20, "rapid")):
        stamp = int(ago(days=days).timestamp())
        data = samples.chesscom(
            url=f"https://www.chess.com/game/live/{stamp}", end_time=stamp, time_class=kind
        )
        saving.save_game(conn, USER_A, chesscom.to_game(data, "me"), "white", account)
    conn.execute(
        "alter table public.accounts drop column auto_import, drop column auto_types,"
        " drop column sync_from, drop column checked_at, drop column behind"
    )
    conn.execute(next(MIGRATIONS.glob("*_import_by_itself.sql")).read_text())
    linked, empty = conn.execute("select * from public.accounts order by id").fetchall()
    assert linked["auto_import"] and linked["auto_types"] == ["blitz", "rapid"]
    assert linked["sync_from"] == ago(days=20)
    assert empty["auto_types"] == ["bullet", "blitz", "rapid"]
