"""What several features share: the one live Stockfish, the user's day and session steps."""

from dataclasses import dataclass, field
from datetime import date

from .analysis.live import LiveEngine

# One engine for the whole app. A newer request stops the older one.
live = LiveEngine()


@dataclass(frozen=True)
class Day:
    """The user's calendar day, and the timezone that says which moments are in it."""

    today: date
    zone: str


@dataclass(frozen=True)
class Step:
    """One part of today's session. See docs/features/README.md for adding one."""

    key: str
    done: int
    total: int  # 0 = nothing to do today, so it isn't shown
    about: dict = field(default_factory=dict)  # whatever its words on the page need
