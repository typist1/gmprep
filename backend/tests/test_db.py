import psycopg
import pytest

from app import db


@pytest.fixture(autouse=True)
def empty_shelf(conn):
    """`conn` points the app at the throwaway database."""
    db._idle.clear()
    yield
    for _, _, left in db._idle:
        left.close()
    db._idle.clear()


def pid(conn) -> int:
    return conn.info.backend_pid


def test_a_connection_is_used_again():
    with db.connect() as first:
        used = pid(first)
        with db.connect() as other:  # the first one is still taken
            assert pid(other) != used
    with db.connect() as again:
        assert pid(again) == used


def test_not_after_an_error():
    with pytest.raises(psycopg.Error), db.connect() as conn:
        conn.execute("select nonsense")
    assert conn.closed and not db._idle


def test_old_and_dropped_ones_are_replaced(conn, monkeypatch):
    with db.connect() as first:
        used = pid(first)
    conn.execute("select pg_terminate_backend(%s)", (used,))
    monkeypatch.setattr(db, "TRUST_SECONDS", -1)  # so it's checked first
    with db.connect() as second:
        assert pid(second) != used
        assert second.execute("select 1 as one").fetchone() == {"one": 1}
    monkeypatch.setattr(db, "KEEP_SECONDS", 0)
    with db.connect() as third:
        assert third is not second and second.closed


def test_another_database_gets_its_own(monkeypatch):
    with db.connect() as first:
        pass
    monkeypatch.setenv("password", "another")
    with db.connect() as second:
        assert second is not first
