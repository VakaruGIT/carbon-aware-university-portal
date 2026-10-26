import pytest

from app.decide import Region, decide

WEST, CENTRAL, SOUTH = Region.WEST, Region.CENTRAL, Region.SOUTH
SCORES = {WEST: 0.0, CENTRAL: 1.0, SOUTH: 0.10}
NOW = 10_000.0


@pytest.mark.parametrize(
    ("current", "best", "last_move", "target"),
    [
        # no best region (no data) -> stay
        (WEST, None, None, None),
        # not placed yet -> first placement, gap and stay time ignored
        (None, WEST, NOW - 1, WEST),
        # already in the best region -> stay
        (WEST, WEST, None, None),
        # south is only 0.10 worse than west -> gap below 0.15 -> stay
        (SOUTH, WEST, None, None),
        # central is 1.0 worse -> clear win -> move
        (CENTRAL, WEST, None, WEST),
        # clear win but moved 100 s ago (< 600 s) -> stay
        (CENTRAL, WEST, NOW - 100, None),
        # clear win and last move 700 s ago -> move
        (CENTRAL, WEST, NOW - 700, WEST),
    ],
)
def test_decision_table(current, best, last_move, target):
    assert decide(current, best, SCORES, last_move, NOW).target == target


def test_current_region_without_score_stays():
    scores = {WEST: 0.0, CENTRAL: None}
    assert decide(CENTRAL, WEST, scores, None, NOW).target is None


def test_demo_mode_short_stay_allows_quick_move():
    # demo: MIN_STAY_SECONDS=60 -> 100 s after the last move is enough
    assert decide(CENTRAL, WEST, SCORES, NOW - 100, NOW, min_stay=60).target == WEST


def test_reason_explains_the_decision():
    assert "0.10 < 0.15" in decide(SOUTH, WEST, SCORES, None, NOW).reason
