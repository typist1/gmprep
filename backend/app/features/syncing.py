"""Brings in new games of the linked accounts by itself. The page asks often, and this
decides whether it's time. See docs/features/sync.md."""

from collections.abc import Generator
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, HTTPException
from psycopg import Connection
from pydantic import BaseModel, Field

from ..config import current_user_id
from ..db import connect
from ..routes.importing import import_lock, run_import, stream
from ..shared import TimeClass
from ..sites.common import Filters

router = APIRouter()

CHECK_EVERY = timedelta(minutes=30)
# Chess.com can share a game a day late, so each check looks back a bit further.
LOOK_BACK = timedelta(days=2)
# About two busy days of games. Each one takes minutes to analyze.
MOST_AT_ONCE = 50

# One statement, so two tabs can never both get the same account. An account that is
# behind waits until everything it brought in is analyzed.
CLAIM = """
update public.accounts a set checked_at = now()
where a.user_id = %(user_id)s and a.auto_import
  and (a.checked_at is null or a.checked_at < now() - %(every)s)
  and not (a.behind and exists (
    select 1 from public.user_games ug join public.games g on g.id = ug.game_id
    where ug.user_id = a.user_id and g.status in ('pending', 'first')))
returning a.id, a.site, a.username, a.auto_types, a.sync_from
"""


def claim_due(conn: Connection, user_id: UUID) -> list[dict]:
    due = conn.execute(CLAIM, {"user_id": user_id, "every": CHECK_EVERY}).fetchall()
    return sorted(due, key=lambda account: account["id"])


def finish(
    conn: Connection, user_id: UUID, account_id: int, started: datetime, more: bool
) -> None:
    """Moves the start forward, unless there are older games still to get."""
    conn.execute(
        "update public.accounts set behind = %s,"
        " sync_from = case when %s then sync_from else greatest(sync_from, %s) end"
        " where user_id = %s and id = %s",
        (more, more, started - LOOK_BACK, user_id, account_id),
    )


def let_go(user_id: UUID, account_ids: list[int]) -> None:
    """The page was closed halfway, so the next visit may go on right away."""
    with connect() as conn:
        conn.execute(
            "update public.accounts set checked_at = null where user_id = %s and id = any(%s)",
            (user_id, account_ids),
        )


def run_sync(user_id: UUID) -> Generator[dict]:
    """Yields `progress` with the games saved so far, then `done`, which also says how many
    accounts were looked at, what went wrong and whether older games are still to come."""
    lock = import_lock(user_id)
    if not lock.acquire(blocking=False):
        yield {"type": "done", "saved": 0, "checked": 0, "behind": False, "problems": []}
        return
    unfinished: list[int] = []
    try:
        with connect() as conn:
            due = claim_due(conn, user_id)
        unfinished = [account["id"] for account in due]
        saved, behind, problems = 0, False, []
        for account in due:
            started, before = datetime.now(timezone.utc), saved
            filters = Filters(set(account["auto_types"]), since=account["sync_from"])
            for event in run_import(
                user_id, account["site"], account["username"], filters, MOST_AT_ONCE - before
            ):
                saved = before + event["saved"]
                if event["type"] == "error":
                    problems.append(
                        f"Couldn't check {account['username']} for new games. {event['message']}"
                    )
                elif event["type"] == "done":
                    behind = behind or event["more"]
                    with connect() as conn:
                        finish(conn, user_id, account["id"], started, event["more"])
                else:
                    yield {"type": "progress", "saved": saved}
            unfinished.remove(account["id"])
        yield {
            "type": "done", "saved": saved, "checked": len(due), "behind": behind,
            "problems": problems,
        }
    finally:
        try:
            if unfinished:
                let_go(user_id, unfinished)
        finally:
            lock.release()


@router.post("/api/sync")
def sync():
    return stream(run_sync(current_user_id()))


class AutoImport(BaseModel):
    on: bool
    types: set[TimeClass] = Field(min_length=1)


@router.post("/api/accounts/{account_id}/auto", status_code=204)
def set_auto_import(account_id: int, body: AutoImport):
    with connect() as conn:
        found = conn.execute(
            "update public.accounts set auto_import = %s, auto_types = %s"
            " where user_id = %s and id = %s returning id",
            (body.on, sorted(body.types), current_user_id(), account_id),
        ).fetchone()
    if found is None:
        raise HTTPException(404, "Account not found.")
