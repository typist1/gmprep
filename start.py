#!/usr/bin/env python3
"""Starts the whole app: the server, the worker and the frontend. Ctrl-C stops all of them.

    ./start.py

If one of them stops by itself, the others are stopped too, so nothing keeps running unseen.
"""

import os
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND, FRONTEND = ROOT / "backend", ROOT / "frontend"
PYTHON, VITE = BACKEND / ".venv/bin/python", FRONTEND / "node_modules/.bin/vite"
PORTS = {"server": 8000, "frontend": 5173}
STOP_SECONDS = 15  # the worker finishes saving first

PROGRAMS = {
    # Without --reload-dir it keeps rescanning .venv.
    "server": (BACKEND, [PYTHON, "-m", "uvicorn", "app.main:app", "--reload", "--reload-dir", "app",
                         "--port", str(PORTS["server"])]),
    "worker": (BACKEND, [PYTHON, "-m", "app.worker"]),
    "frontend": (FRONTEND, [VITE, "--port", str(PORTS["frontend"]), "--strictPort"]),
}


def is_taken(port: int) -> bool:
    for family, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        with socket.socket(family) as test:
            if test.connect_ex((host, port)) == 0:
                return True
    return False


def problems() -> list[str]:
    found = []
    if not PYTHON.exists():
        found.append("backend/.venv is missing. In backend/: python3 -m venv .venv"
                     " && .venv/bin/pip install -r requirements.txt")
    if not (BACKEND / ".env").exists():
        found.append("backend/.env is missing. Copy backend/.env.example and fill it in.")
    if not VITE.exists():
        found.append("The frontend isn't installed. In frontend/: npm install")
    for name, port in PORTS.items():
        if is_taken(port):
            found.append(f"Port {port} is taken, so the {name} can't start. Is it already running?")
    return found


def show(name: str, process: subprocess.Popen) -> None:
    for line in process.stdout:
        print(f"{name:>8} | {line}", end="", flush=True)


def start(name: str) -> subprocess.Popen:
    folder, command = PROGRAMS[name]
    process = subprocess.Popen(
        command, cwd=folder, env={**os.environ, "PYTHONUNBUFFERED": "1"},
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, errors="replace",
        start_new_session=True,  # so Ctrl-C only reaches this script, which stops them in order
    )
    threading.Thread(target=show, args=(name, process), daemon=True).start()
    return process


def stop(running: dict[str, subprocess.Popen]) -> None:
    for process in running.values():
        if process.poll() is None:
            process.terminate()
    end = time.monotonic() + STOP_SECONDS
    for name, process in running.items():
        try:
            process.wait(max(0, end - time.monotonic()))
        except subprocess.TimeoutExpired:
            print(f"The {name} didn't stop in time, so it was ended.")
        try:
            os.killpg(process.pid, signal.SIGKILL)  # anything it left behind
        except (ProcessLookupError, PermissionError):
            pass


def interrupt(*_) -> None:
    raise KeyboardInterrupt


def main() -> int:
    if found := problems():
        print("\n".join(found))
        return 1
    # Closing the terminal window stops everything too.
    for each in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(each, interrupt)
    running, code = {}, 0
    try:
        for name in PROGRAMS:
            running[name] = start(name)
        print(f"Open http://localhost:{PORTS['frontend']}. Ctrl-C stops everything.\n", flush=True)
        while not (ended := [name for name in running if running[name].poll() is not None]):
            time.sleep(0.5)
        time.sleep(0.2)  # its last lines
        print(f"\nThe {ended[0]} stopped by itself. Stopping the rest.")
        code = 1
    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        for each in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(each, signal.SIG_IGN)  # a second Ctrl-C must not leave some running
        stop(running)
    return code


if __name__ == "__main__":
    sys.exit(main())
