"""Runs the whole app on a throwaway database, never on Supabase.

    backend/.venv/bin/python tools/demo.py [--data FOLDER] [--api 8100] [--web 5200] [-- COMMAND]

With a COMMAND it runs that against the app and stops. Otherwise it stays up until
Ctrl-C. `--data` is a folder of table copies (NAME.copy and NAME.cols). Without it the
database has a few sample games. The worker isn't started, and Chess.com and Lichess can't
be reached, so nobody's username is sent anywhere.
"""

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
NOWHERE = "http://127.0.0.1:9"
# Loaded in this order, so rows never point at something that isn't there yet.
TABLES = ["accounts", "games", "user_games", "moves", "mistakes", "puzzle_progress", "attempts"]


def load_copies(conn, folder: Path) -> str:
    users = json.loads((folder / "users.json").read_text())
    for user in users:
        conn.execute("insert into auth.users values (%s)", (user,))
    for table in TABLES:
        columns = (folder / f"{table}.cols").read_text()
        with conn.cursor() as cursor, cursor.copy(
            f"copy public.{table} ({columns}) from stdin"
        ) as copy:
            copy.write((folder / f"{table}.copy").read_bytes())
        if "id" in columns.split(","):
            conn.execute(
                f"select setval(pg_get_serial_sequence('public.{table}', 'id'),"
                f" (select coalesce(max(id), 1) from public.{table}))"
            )
    conn.execute("analyze")
    return users[0]


def add_samples(conn) -> str:
    from app import worker
    from app.analysis import jobs
    from app.features.importing import saving
    from app.sites import chesscom
    from tests import samples
    from tests.conftest import USER_A
    from tests.test_evaluation import FakeEngine
    from tests.test_worker import BAD_MOVES

    conn.execute("insert into auth.users values (%s)", (USER_A,))
    for number in range(4):
        url = f"https://www.chess.com/game/live/{number}"
        saving.save_game(conn, USER_A, chesscom.to_game(samples.chesscom(url=url), "me"), "white")
    engine = FakeEngine(cp=0, scores=BAD_MOVES)
    while game := jobs.claim_next(conn):
        worker.process(conn, engine, game, (12, 3))
    return USER_A


def wait_for(url: str) -> None:
    for _ in range(150):
        try:
            urllib.request.urlopen(url, timeout=5).read()
            return
        except OSError:
            time.sleep(0.2)
    raise SystemExit(f"{url} did not start")


def stop(*_) -> None:
    raise KeyboardInterrupt


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path)
    parser.add_argument("--api", default="8100")
    parser.add_argument("--web", default="5200")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    options = parser.parse_args()
    command = [part for part in options.command if part != "--"]
    signal.signal(signal.SIGTERM, stop)

    from tests.conftest import MIGRATIONS, postgres_bin

    tools, folder = postgres_bin(), Path(tempfile.mkdtemp(prefix="gmd", dir="/tmp"))
    quiet = {"check": True, "stdout": subprocess.DEVNULL}
    data, running = folder / "data", []
    subprocess.run([tools / "initdb", "-D", data, "-U", "postgres", "-A", "trust"], **quiet)
    server = f"-k {folder} -p 55441 -c listen_addresses=''"
    subprocess.run(
        [tools / "pg_ctl", "-D", data, "-o", server, "-l", folder / "log", "-w", "start"], **quiet
    )
    try:
        os.environ["DATABASE_URL"] = f"host={folder} port=55441 user=postgres dbname=postgres"
        os.environ["password"] = ""
        from app import db

        with db.connect() as conn:
            conn.execute("create schema auth; create table auth.users (id uuid primary key)")
            for path in sorted(MIGRATIONS.glob("*.sql")):
                conn.execute(path.read_text())
            user = load_copies(conn, options.data) if options.data else add_samples(conn)
            conn.execute("update public.accounts set auto_import = false")
        # A proxy that isn't there: requests to other sites fail right away.
        env = {**os.environ, "HTTP_PROXY": NOWHERE, "HTTPS_PROXY": NOWHERE,
               "NO_PROXY": "127.0.0.1,localhost", "user_id": user, "API_PORT": options.api}
        running.append(subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--port", options.api,
             "--log-level", "warning"],
            cwd=ROOT / "backend", env=env,
        ))
        running.append(subprocess.Popen(
            ["node_modules/.bin/vite", "--port", options.web, "--strictPort",
             "--host", "127.0.0.1", "--bypass-lock"],
            cwd=ROOT / "frontend", env=env, stdout=subprocess.DEVNULL,
        ))
        wait_for(f"http://127.0.0.1:{options.api}/api/accounts")
        wait_for(f"http://127.0.0.1:{options.web}/")
        address = f"http://127.0.0.1:{options.web}"
        print(f"Ready: {address}", flush=True)
        if command:
            return subprocess.run(command, env={**env, "DEMO": address}).returncode
        signal.pause()
    except KeyboardInterrupt:
        pass
    finally:
        for process in running:
            process.terminate()
        for process in running:
            process.wait()
        subprocess.run([tools / "pg_ctl", "-D", data, "-m", "immediate", "stop"], **quiet)
        shutil.rmtree(folder, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
