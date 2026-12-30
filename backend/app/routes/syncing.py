"""Automatic imports. The logic is in `app/features/syncing.py`."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..config import current_user_id
from ..db import connect
from ..features import syncing
from ..features.importing import stream
from ..shared import TimeClass

router = APIRouter()


@router.post("/api/sync")
def sync():
    return stream(syncing.run_sync(current_user_id()))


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
