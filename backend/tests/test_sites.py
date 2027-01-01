import json
from datetime import datetime, timezone

import pytest

from app.sites import chesscom, common, lichess
from app.sites.common import Filters, ImportFailed, Notice
from app.sites.parse import ParsedGame, parse_pasted

from . import samples


class FakeResponse:
    def __init__(self, data=None, status=200, lines=()):
        self.data, self.status_code, self.lines = data, status, lines
        self.ok = status < 400

    def json(self):
        return self.data

    def iter_lines(self):
        return iter(self.lines)

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass


@pytest.fixture
def web(monkeypatch):
    """Maps url endings to responses and records what was requested."""
    pages, calls = {}, []

    def get(url, **options):
        calls.append((url, options))
        page = next(page for ending, page in pages.items() if url.endswith(ending))
        return page.pop(0) if isinstance(page, list) else page

    monkeypatch.setattr(common.requests, "get", get)
    monkeypatch.setattr(common.time, "sleep", lambda _: None)
    return pages, calls


def at(year, month, day):
    return datetime(year, month, day, tzinfo=timezone.utc)


def month_page(*days, **changes):
    games = [
        samples.chesscom(url=f"https://www.chess.com/game/live/{int(d.timestamp())}",
                         end_time=int(d.timestamp()), **changes)
        for d in days
    ]
    return FakeResponse({"games": games})


def only_games(items):
    return [item for item in items if isinstance(item, ParsedGame)]


@pytest.fixture
def chesscom_months(web):
    pages, calls = web
    urls = [f"https://api.chess.com/pub/player/me/games/2024/0{m}" for m in (1, 2, 3)]
    pages["/archives"] = FakeResponse({"archives": urls})
    pages["2024/01"] = month_page(at(2024, 1, 5), at(2024, 1, 20))
    pages["2024/02"] = month_page(at(2024, 2, 10))
    pages["2024/03"] = month_page(at(2024, 3, 1), at(2024, 3, 9))
    return calls


def test_chesscom_date_range(chesscom_months):
    filters = Filters({"bullet"}, since=at(2024, 1, 10), until=at(2024, 2, 15))
    found = only_games(chesscom.fetch_games("me", filters))
    assert [g.date_played for g in found] == [at(2024, 2, 10), at(2024, 1, 20)]
    assert not any(url.endswith("2024/03") for url, _ in chesscom_months)


def test_chesscom_count_stops_early(chesscom_months):
    found = only_games(chesscom.fetch_games("me", Filters({"bullet"}, count=2)))
    assert [g.date_played for g in found] == [at(2024, 3, 9), at(2024, 3, 1)]
    assert len(chesscom_months) == 2


def test_chesscom_without_limits_gets_everything(chesscom_months):
    found = only_games(chesscom.fetch_games("me", Filters({"bullet"})))
    assert len(found) == 5 and found[-1].date_played == at(2024, 1, 5)


def test_lichess_without_limits_gets_everything(web):
    pages, calls = web
    found = [samples.lichess(id=f"{n:08}") for n in range(3)] + [samples.lichess(variant="atomic")]
    pages["/me"] = FakeResponse(lines=[json.dumps(each).encode() for each in found])
    assert len(only_games(lichess.fetch_games("me", Filters({"bullet"})))) == 3
    assert not {"since", "until", "max"} & set(calls[0][1]["params"])


def test_chesscom_type_filter(chesscom_months):
    assert only_games(chesscom.fetch_games("me", Filters({"rapid"}, count=5))) == []


def test_unknown_player(web):
    web[0]["/archives"] = FakeResponse(status=404)
    with pytest.raises(ImportFailed, match="No player"):
        list(chesscom.fetch_games("nobody", Filters({"bullet"}, count=1)))


def test_rate_limit_retries_once(web):
    web[0]["/archives"] = [FakeResponse(status=429), FakeResponse({"archives": []})]
    items = list(chesscom.fetch_games("me", Filters({"bullet"}, count=1)))
    assert isinstance(items[0], Notice)
    web[0]["/archives"] = [FakeResponse(status=429), FakeResponse(status=429)]
    with pytest.raises(ImportFailed, match="limiting"):
        list(chesscom.fetch_games("me", Filters({"bullet"}, count=1)))


def test_lichess_filters_and_count(web):
    pages, calls = web
    variants = [samples.lichess(variant="atomic"), samples.lichess(), samples.lichess(id="b" * 8)]
    pages["/me"] = FakeResponse(lines=[json.dumps(v).encode() for v in variants])
    found = only_games(lichess.fetch_games("me", Filters({"bullet", "daily"}, count=1)))
    assert [g.url for g in found] == ["https://lichess.org/abcd1234"]
    assert calls[0][1]["params"]["perfType"] == "ultraBullet,bullet,correspondence"


def test_uuid_link_becomes_real_url(web):
    pages, calls = web
    data = samples.chesscom()
    pages["2024/01"] = FakeResponse({"games": [data]})
    pgn = data["pgn"].replace("[Result", '[EndDate "2024.01.01"]\n[Result')
    cache = {}
    for _ in range(2):
        assert chesscom.resolve_uuid_link(parse_pasted(pgn), cache) == data["url"]
    assert len(calls) == 1
    pages["2024/01"] = FakeResponse(status=404)
    assert samples.UUID in chesscom.resolve_uuid_link(parse_pasted(pgn), {})


@pytest.mark.parametrize("name", ["", "a/../b", "x?y", "a" * 31])
def test_bad_usernames(name):
    with pytest.raises(ImportFailed):
        common.check_username(name)
