"""A throwaway Postgres built from the real migrations. Never touches Supabase."""

import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from app import db

MIGRATIONS = Path(__file__).resolve().parents[2] / "supabase" / "migrations"
USER_A = "00000000-0000-0000-0000-00000000000a"
USER_B = "00000000-0000-0000-0000-00000000000b"


def postgres_bin() -> Path | None:
    psql = shutil.which("psql")
    folder = Path(psql).resolve().parent if psql else None
    return folder if folder and (folder / "initdb").exists() else None


@pytest.fixture(scope="session")
def server():
    tools = postgres_bin()
    if tools is None:
        pytest.skip("Postgres server tools are not installed")
    root = Path(tempfile.mkdtemp(prefix="gmp", dir="/tmp"))  # socket paths must be short
    data = root / "data"
    quiet = {"check": True, "stdout": subprocess.DEVNULL}
    try:
        subprocess.run([tools / "initdb", "-D", data, "-U", "postgres", "-A", "trust"], **quiet)
        # Nothing here has to survive a crash, and skipping that makes every test faster.
        options = f"-k {root} -p 55439 -c listen_addresses='' -c fsync=off -c full_page_writes=off"
        log = root / "log"
        subprocess.run([tools / "pg_ctl", "-D", data, "-o", options, "-l", log, "-w", "start"], **quiet)
        try:
            yield f"host={root} port=55439 user=postgres dbname=postgres"
        finally:
            subprocess.run([tools / "pg_ctl", "-D", data, "-m", "immediate", "stop"], **quiet)
    finally:
        shutil.rmtree(root)


@pytest.fixture
def conn(server, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", server)
    monkeypatch.setenv("user_id", USER_A)
    with db.connect() as conn:
        conn.execute("drop schema if exists auth cascade; drop schema public cascade; create schema public")
        conn.execute("create schema auth; create table auth.users (id uuid primary key)")
        for path in sorted(MIGRATIONS.glob("*.sql")):
            conn.execute(path.read_text())
        conn.execute("insert into auth.users values (%s), (%s)", (USER_A, USER_B))
        yield conn
