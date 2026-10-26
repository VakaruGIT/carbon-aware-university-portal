"""Move or stay? The decision table from the README (decision 006). No I/O."""

from dataclasses import dataclass
from enum import StrEnum


class Region(StrEnum):
    """The 3 abstract regions = values of the `region` node label."""

    WEST = "west"
    CENTRAL = "central"
    SOUTH = "south"


@dataclass(frozen=True)
class Decision:
    target: Region | None  # region to move to; None = stay
    reason: str  # short text for logs and GET /status


def decide(
    current: Region | None,
    best: Region | None,
    scores: dict[Region, float | None],
    last_move: float | None,
    now: float,
    min_gap: float = 0.15,
    min_stay: float = 600,
) -> Decision:
    """Decide for one Deployment.

    current   region the Deployment is pinned to (None = not placed yet)
    best      best region from carbon-service (None = no data)
    scores    score per region, lower is better
    last_move unix time of the last move (None = never moved)
    """
    if best is None:
        return Decision(None, "no data from carbon-service")
    if current is None:
        return Decision(best, f"first placement in {best}")
    if current == best:
        return Decision(None, f"already in best region {best}")

    current_score = scores.get(current)
    if current_score is None:
        return Decision(None, f"no score for current region {current}")

    gap = current_score - scores[best]
    if gap < min_gap:
        return Decision(None, f"{best} better by {gap:.2f} < {min_gap}")

    if last_move is not None and now - last_move < min_stay:
        return Decision(None, f"moved {now - last_move:.0f} s ago < {min_stay:.0f} s")

    return Decision(best, f"{best} better by {gap:.2f} >= {min_gap}")
