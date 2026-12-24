"""Endgames with 7 pieces or fewer, where Lichess's tablebase knows the result of every move.

Some come from the user's games, where they gave the result away. The others are the ones to
know by heart. The reasons are in docs/features/endgames.md.
"""

from .exercises import step
from .routes import router

__all__ = ["router", "step"]
