"""Enter demo (README -> Demo mode): the steps visit two other regions and end on live data."""

from pathlib import Path

import pytest

from app.showcase import CLEAN_SCENARIOS, Highlight, Region, Scenario, tour_steps


def moves(steps: list[dict]) -> list[Region]:
    """The regions the clean steps send demo to, in order."""
    return [CLEAN_SCENARIOS[s["scenario"]] for s in steps if s["scenario"] in CLEAN_SCENARIOS]


@pytest.mark.parametrize("current", list(Region))
def test_both_moves_go_to_regions_demo_is_not_in(current):
    """A step that says "the services move" must really move them."""
    a, b = moves(tour_steps(current))
    assert a != current
    assert b not in {current, a}


def test_unknown_start_still_visits_two_regions():
    a, b = moves(tour_steps(None))
    assert a != b


def test_demo_starts_and_ends_on_live_data():
    steps = tour_steps(Region.CENTRAL)
    assert steps[0]["scenario"] is Scenario.LIVE
    assert steps[-1]["scenario"] is Scenario.LIVE
    assert [s["number"] for s in steps] == list(range(1, len(steps) + 1))


def test_close_call_shows_anti_flapping_after_a_move():
    scenarios = [s["scenario"] for s in tour_steps(Region.WEST)]
    assert scenarios.index(Scenario.CLOSE_CALL) == 2  # demo has just moved to A


def test_every_box_is_short_and_points_at_a_part_of_the_page():
    """The box is a tutorial hint, not a paragraph."""
    for step in tour_steps(Region.SOUTH):
        assert step["highlight"] in set(Highlight)
        assert len(step["title"]) <= 40
        assert len(step["text"]) <= 80
        assert step["text"].endswith(".")


def test_every_highlight_is_a_part_of_the_page():
    """The page highlights an element by id; a renamed id would silently highlight nothing."""
    page = (Path(__file__).parent.parent / "app" / "static" / "index.html").read_text()
    for part in Highlight:
        assert f'id="{part}"' in page
    for control in ("demo-enter", "demo-box", "demo-next", "demo-exit"):
        assert f'id="{control}"' in page
