"""Connections to the database. Opening one takes over half a second, so they are used again."""

import threading
import time

import psycopg
from psycopg.pq import TransactionStatus
from psycopg.rows import dict_row

from .config import database_password, database_url

KEEP_SECONDS = 60  # by the wall clock, so none survives the laptop's sleep
TRUST_SECONDS = 5  # used this recently, it's still there
MOST_IDLE = 4

_idle: list[tuple[float, tuple, "Connection"]] = []
_lock = threading.Lock()


class Connection(psycopg.Connection):
    """Goes back on the shelf at the end of a `with` instead of closing. Not after an error,
    since nobody knows what state it's in."""

    key: tuple = ()

    def __exit__(self, kind, error, trace) -> None:
        healthy = not self.closed and self.info.transaction_status == TransactionStatus.IDLE
        if kind is None and healthy:
            with _lock:
                if len(_idle) < MOST_IDLE:
                    _idle.append((time.time(), self.key, self))
                    return
        super().__exit__(kind, error, trace)


def _from_shelf(key: tuple) -> Connection | None:
    """The newest one that still works."""
    while True:
        with _lock:
            if not _idle:
                return None
            since, its_key, conn = _idle.pop()
        age = time.time() - since
        try:
            if its_key == key and 0 <= age < KEEP_SECONDS:
                if age > TRUST_SECONDS:
                    conn.execute("select 1")
                return conn
        except psycopg.Error:
            pass  # the server hung up in the meantime
        conn.close()


def connect() -> psycopg.Connection:
    """Use it in a `with`. Don't change session settings: the next user would get them."""
    key = database_url(), database_password()
    if conn := _from_shelf(key):
        return conn
    # Prepared statements are off so any Supabase pooler mode works.
    conn = Connection.connect(
        key[0],
        password=key[1],
        autocommit=True,
        row_factory=dict_row,
        prepare_threshold=None,
        connect_timeout=15,
    )
    conn.key = key
    return conn
