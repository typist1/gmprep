"""Preparing for one player: what they play, and where it meets the user's own openings.

See docs/features/opponents.md. Their games are kept in `opponents`, never in `games`.
"""

from .routes import router

__all__ = ["router"]
