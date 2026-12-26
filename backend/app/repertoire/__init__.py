"""The moves the user means to play, one per position, and how their games compare.

Lines aren't stored. They come from following the saved moves from the start, so ways into
the same position share one answer. A saved move that can't be reached that way is "set
aside": it stays saved but counts for nothing until the lines lead there again.
"""

from .lines import cards, cards_of
from .routes import router

__all__ = ["cards", "cards_of", "router"]
