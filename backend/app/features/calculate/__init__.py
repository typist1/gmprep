"""Calculate: hard positions from the user's games, worked out in the head and written down.

`finding.py` is the worker's part, `grading.py` checks what was written. The reasons are in
docs/features/calculate.md.
"""

from .routes import router

__all__ = ["router"]
