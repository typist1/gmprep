import os
import shutil
from pathlib import Path
from uuid import UUID

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


class ConfigError(Exception):
    pass


def _require(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigError(f"{name} is missing from backend/.env")
    return value


def database_url() -> str:
    return _require("DATABASE_URL")


def database_password() -> str | None:
    """Kept out of DATABASE_URL so special characters need no encoding."""
    return os.environ.get("password") or None


def stockfish_path() -> str:
    wanted = os.environ.get("STOCKFISH_PATH", "").strip() or "stockfish"
    found = shutil.which(wanted) #which stockfish to find stockfish path with terminal
    if not found:
        raise ConfigError(
            f"Stockfish not found ({wanted}). Install it with `brew install stockfish`"
            " or set STOCKFISH_PATH in backend/.env"
        )
    return found


def _depth(name: str, default: int) -> int:
    value = os.environ.get(name, "").strip() or str(default)
    if not value.isdecimal() or not 1 <= int(value) <= 40:
        raise ConfigError(f"{name} in backend/.env must be a number from 1 to 40")
    return int(value)


def first_depth() -> int:
    """How deep pass 1 looks at each position."""
    return _depth("FIRST_DEPTH", 14)


def second_depth() -> int:
    """How deep pass 2 looks at each of the user's mistakes."""
    return _depth("SECOND_DEPTH", 18)


def worker_count() -> int:
    """How many games are analyzed at once. Each one keeps a CPU core busy."""
    value = os.environ.get("WORKERS", "").strip() or "2"
    if not value.isdecimal() or not 1 <= int(value) <= 16:
        raise ConfigError("WORKERS in backend/.env must be a number from 1 to 16")
    return int(value)


def lichess_token() -> str | None:
    """Only needed to see what players like the user play. Never goes to the page or a log."""
    return os.environ.get("LICHESS_TOKEN", "").strip() or None


def current_user_id() -> UUID:
    """The one place that decides who the user is. Replace when login is added."""
    try:
        return UUID(_require("user_id"))
    except ValueError:
        raise ConfigError("user_id in backend/.env is not a valid UUID") from None
