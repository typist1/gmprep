"""The Chess.com and Lichess accounts the user imports from."""

from collections.abc import Iterable
from uuid import UUID

from psycopg import Connection

from ...errors import NotFound

def list_accounts(conn: Connection, user_id: UUID) -> list[dict]:
    return conn.execute(
        "select id, site, username, last_synced, auto_import, auto_types from public.accounts"
        " where user_id = %s order by site, username",
        (user_id,),
    ).fetchall()


def get_or_create_account(
    conn: Connection, user_id: UUID, site: str, username: str, time_classes: Iterable[str]
) -> int:
    """The game types are only kept for a new account, as the ones it brings in by itself."""
    return conn.execute(
        "insert into public.accounts (user_id, site, username, auto_types)"
        " values (%s, %s, %s, %s)"
        " on conflict (user_id, site, username) do update set username = excluded.username"
        " returning id",
        (user_id, site, username.lower(), sorted(time_classes)),
    ).fetchone()["id"]


def mark_synced(conn: Connection, user_id: UUID, account_id: int) -> None:
    """After the first import, games older than its newest one were left out on purpose.
    Later imports don't move `sync_from`, since they can leave gaps."""
    conn.execute(
        "update public.accounts a set last_synced = now(),"
        " sync_from = case when a.last_synced is null then greatest(a.sync_from, ("
        "   select max(g.date_played) from public.user_games ug"
        "   join public.games g on g.id = ug.game_id"
        "   where ug.user_id = a.user_id and ug.account_id = a.id)) else a.sync_from end"
        " where a.id = %s and a.user_id = %s",
        (account_id, user_id),
    )


def set_auto_import(
    conn: Connection, user_id: UUID, account_id: int, on: bool, time_classes: Iterable[str]
) -> None:
    found = conn.execute(
        "update public.accounts set auto_import = %s, auto_types = %s"
        " where user_id = %s and id = %s returning id",
        (on, sorted(time_classes), user_id, account_id),
    ).fetchone()
    if found is None:
        raise NotFound("Account not found.")
