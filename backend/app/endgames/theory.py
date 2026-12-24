"""Endgames to know by heart, easiest kind first.

The result of each was checked with the tablebase: tests/endgame_facts.json has its answers.
To add one, add its answer there too.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Known:
    key: str
    group: str
    name: str
    position: str  # the user is the side to move
    goal: str  # 'win' or 'draw'
    idea: str  # shown once it's over


PAWNS, ROOKS, QUEENS, MINOR = "Pawns", "Rooks", "Queen against a pawn", "Bishops and knights"

THEORY = [
    Known("spare-move", PAWNS, "A spare pawn move", "8/4k3/8/4K3/8/4P3/8/8 w - -", "win",
          "With the kings facing each other, whoever has to move gives way. A spare pawn move"
          " passes the turn to the other side."),
    Known("opposition", PAWNS, "Stop the king", "8/8/3k4/8/3PK3/8/8/8 b - -", "draw",
          "Step straight back in front of the king or the pawn, so you can always answer the"
          " king by facing it."),
    Known("far-opposition", PAWNS, "Kings far apart", "4k3/8/8/8/8/8/4P3/4K3 w - -", "win",
          "The king goes first and the pawn waits. Get the king two ranks ahead of the pawn."),
    Known("triangle", PAWNS, "Lose a move", "8/2k5/p1P5/P2K4/8/8/8/8 w - -", "win",
          "Your king has three squares to go around on and the other king only has two. Come"
          " back to the same position with the other side to move."),
    Known("last-square", PAWNS, "Who attacks first", "8/8/6K1/4p3/4P3/2k5/8/8 w - -", "win",
          "Two blocked pawns: the king that has to move next to them loses its pawn. Come"
          " the way that makes you the one who gets there second."),
    Known("two-aims", PAWNS, "One king, two jobs", "7K/8/k1P5/7p/8/8/8/8 w - -", "draw",
          "A king on the diagonal goes after their pawn and helps its own at the same time."
          " Richard Réti's famous study."),
    Known("lucena", ROOKS, "Lucena position", "1K6/1P1k4/8/8/8/8/r7/2R5 w - -", "win",
          "Drive the king one file away, then put the rook on the fourth rank. It blocks the"
          " checks when your king comes out."),
    Known("cut-off", ROOKS, "King cut off", "1r6/8/5k2/8/1P6/1K6/8/4R3 w - -", "win",
          "The rook keeps their king away from the pawn. The further away it's kept, the less"
          " far the pawn has to be."),
    Known("skewer", ROOKS, "Rook in front of its pawn", "R7/P4k2/8/8/8/8/r7/6K1 w - -", "win",
          "With the king on the second-last rank, threaten to queen. Taking the pawn runs into"
          " a skewer. That's why the defending king belongs on g7 or h7."),
    Known("rook-and-pawn", ROOKS, "Rook against a pawn", "8/8/8/1K6/8/3pk3/8/7R w - -", "win",
          "The rook alone can't stop a pawn that its king helps. Bring your own king first."),
    Known("philidor", ROOKS, "Philidor position", "4k3/R7/8/3KP3/8/8/8/1r6 b - -", "draw",
          "Keep the rook on the third rank from your side, so the king can't come forward. Once"
          " the pawn steps there, go behind and give checks."),
    Known("short-side", ROOKS, "King on the short side", "4k3/R7/4K3/4P3/8/8/8/1r6 b - -", "draw",
          "The king goes to the side with fewer files. The rook needs the longer side to check"
          " from."),
    Known("vancura", ROOKS, "Against a rook pawn", "R7/6k1/P7/8/1K6/8/8/5r2 b - -", "draw",
          "Attack the pawn from the side. Their rook can't leave it, and when the king comes to"
          " help, you check it from the side. Vancura's defense."),
    Known("passive-rook", ROOKS, "Rook on the back rank", "1r4k1/R7/6K1/6P1/8/8/8/8 b - -", "draw",
          "Waiting on the back rank is enough against a knight or rook pawn, because their king"
          " has no room on the other side. Against other pawns it loses."),
    Known("queen-wins", QUEENS, "Center pawn", "6K1/8/8/8/8/1Q6/3pk3/8 w - -", "win",
          "Check until the king has to step in front of its pawn. Each time it does, your king"
          " gets one move closer."),
    Known("queen-stalemate", QUEENS, "Bishop pawn", "8/8/8/5K2/8/1Q6/2p5/1k6 b - -", "draw",
          "Go to the corner. Taking the pawn is stalemate, so the other king never gets time to"
          " come closer."),
    Known("wrong-bishop", MINOR, "The wrong bishop", "8/4k3/8/5K2/7P/8/4B3/8 b - -", "draw",
          "The bishop can't cover the corner where the pawn queens. A king in that corner can't"
          " be driven out."),
    Known("knight-stops-pawn", MINOR, "Knight against a pawn", "8/8/8/8/3N4/p7/8/k6K w - -", "draw",
          "Rook pawns are the hardest for a knight. It holds one by forks and by attacking the"
          " square in front of it in time."),
    Known("opposite-bishops", MINOR, "Bishops on different colors",
          "8/2b1k3/8/3PP3/4K3/3B4/8/8 b - -", "draw",
          "Tie them to a pawn by attacking it with the bishop, and block the squares their"
          " bishop can't reach. Even two extra pawns aren't enough."),
    Known("rook-and-bishop", MINOR, "Bishop against a rook", "6k1/8/6K1/8/2b5/8/8/3R4 b - -", "draw",
          "Stay by a corner that the bishop can't cover. There, blocking a check with the bishop"
          " ends in stalemate."),
    Known("rook-and-knight", MINOR, "Knight against a rook", "5k2/3n4/4K3/8/8/8/8/R7 b - -", "draw",
          "Keep the knight close to the king. Away from it, the rook can trap it."),
    Known("second-rank", MINOR, "Rook and bishop against a rook",
          "8/3rk3/8/4K3/2B5/8/8/R7 b - -", "draw",
          "Hold the second rank with king and rook, and don't get pushed to the last one."),
]

BY_KEY = {known.key: known for known in THEORY}
