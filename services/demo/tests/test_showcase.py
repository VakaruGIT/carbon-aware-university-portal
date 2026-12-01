import json
from pathlib import Path

import pytest

from app.showcase import (
    CLEAN,
    DEFAULT_MAP_POINTS,
    DIRTY,
    Region,
    Scenario,
    moves_from_prometheus,
    parse_map_points,
    scenario_override,
)

WEST, CENTRAL, SOUTH = Region.WEST, Region.CENTRAL, Region.SOUTH


@pytest.mark.parametrize(
    ("scenario", "clean"),
    [
        (Scenario.SOUTH_CLEAN, "south"),
        (Scenario.WEST_CLEAN, "west"),
        (Scenario.CENTRAL_CLEAN, "central"),
    ],
)
def test_clean_scenarios_make_one_region_clean_and_the_others_dirty(scenario, clean):
    body = scenario_override(scenario, WEST, {})
    assert body[clean] == CLEAN
    assert all(v == DIRTY for r, v in body.items() if r != clean)
    assert set(body) == {"west", "central", "south"}


def test_live_means_delete_the_override():
    assert scenario_override(Scenario.LIVE, SOUTH, {}) is None


def test_price_spike_keeps_live_carbon_of_the_current_region():
    body = scenario_override(Scenario.PRICE_SPIKE, SOUTH, {SOUTH: 77.0})
    assert body == {"south": {"carbon_gco2_kwh": 77.0, "price_eur_mwh": 400}}


def test_close_call_stays_below_the_scheduler_gap():
    """Same scoring as carbon-service (0.7 carbon + 0.3 price, min-max): gap must be < 0.15."""
    body = scenario_override(Scenario.CLOSE_CALL, CENTRAL, {})
    carbon = {r: v["carbon_gco2_kwh"] for r, v in body.items()}
    price = {r: v["price_eur_mwh"] for r, v in body.items()}

    def norm(values):
        low, high = min(values.values()), max(values.values())
        return {r: (v - low) / (high - low) for r, v in values.items()}

    c, p = norm(carbon), norm(price)
    score = {r: 0.7 * c[r] + 0.3 * p[r] for r in body}
    best = min(score, key=score.get)
    assert best != "central"  # another region is better ...
    assert score["central"] - score[best] < 0.15  # ... but not enough to move


def series(region, times):
    return {"metric": {"region": region}, "values": [[t, "1"] for t in times]}


def test_history_lists_moves_newest_first():
    result = [series("central", [0, 30]), series("west", [60, 90]), series("south", [120])]
    assert moves_from_prometheus(result) == [
        {"time": 120.0, "from": "west", "to": "south"},
        {"time": 60.0, "from": "central", "to": "west"},
    ]


def test_history_without_moves_is_empty():
    assert moves_from_prometheus([series("west", [0, 30, 60])]) == []


def test_map_points_default_and_custom():
    assert parse_map_points(None)[SOUTH]["name"] == "Spain"
    custom = parse_map_points('{"west": {"name": "X", "lat": 1, "lon": 2}, "mars": {}}')
    assert custom == {WEST: {"name": "X", "lat": 1, "lon": 2}}


def test_every_default_region_has_a_country_shape():
    path = Path(__file__).parents[1] / "app/static/vendor/natural-earth/countries.json"
    features = json.loads(path.read_text(encoding="utf-8"))["features"]
    shapes = {f["properties"]["shape"] for f in features}
    assert {point["shape"] for point in DEFAULT_MAP_POINTS.values()} == shapes
