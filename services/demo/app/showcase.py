"""Showcase logic without I/O: scenarios, move history, map points. Decision 016."""

import json
from enum import StrEnum


class Region(StrEnum):
    """The 3 abstract regions (values of the `region` node label)."""

    WEST = "west"
    CENTRAL = "central"
    SOUTH = "south"


class Scenario(StrEnum):
    """Buttons on the showcase page (README -> Scenarios)."""

    SOUTH_CLEAN = "south-clean"
    WEST_CLEAN = "west-clean"
    CENTRAL_CLEAN = "central-clean"
    PRICE_SPIKE = "price-spike"
    CLOSE_CALL = "close-call"
    LIVE = "live"


CLEAN = {"carbon_gco2_kwh": 10, "price_eur_mwh": 10}
DIRTY = {"carbon_gco2_kwh": 500, "price_eur_mwh": 150}
CLEAN_SCENARIOS = {
    Scenario.SOUTH_CLEAN: Region.SOUTH,
    Scenario.WEST_CLEAN: Region.WEST,
    Scenario.CENTRAL_CLEAN: Region.CENTRAL,
}


def scenario_override(
    scenario: Scenario,
    current: Region | None,
    live_carbon: dict[Region, float | None],
) -> dict | None:
    """Override body for carbon-service POST /override; None means DELETE (back to live).

    current     region demo is in now (None -> treat as west)
    live_carbon current carbon per region, used by "price spike" to keep carbon unchanged
    """
    if scenario is Scenario.LIVE:
        return None
    if scenario in CLEAN_SCENARIOS:
        clean = CLEAN_SCENARIOS[scenario]
        return {str(r): CLEAN if r == clean else DIRTY for r in Region}

    here = current or Region.WEST
    others = [r for r in Region if r != here]
    if scenario is Scenario.PRICE_SPIKE:
        carbon = live_carbon.get(here)
        return {
            str(here): {
                "carbon_gco2_kwh": carbon if carbon is not None else 300,
                "price_eur_mwh": 400,
            }
        }
    # CLOSE_CALL: another region is only slightly better -> gap < 0.15 -> no move
    return {
        str(here): {"carbon_gco2_kwh": 100, "price_eur_mwh": 80},
        str(others[0]): {"carbon_gco2_kwh": 90, "price_eur_mwh": 78},
        str(others[1]): {"carbon_gco2_kwh": 300, "price_eur_mwh": 150},
    }


def moves_from_prometheus(result: list[dict]) -> list[dict]:
    """Prometheus range result of `scheduler_workload_region{...} == 1` -> list of moves.

    Each series has a `region` label and [time, "1"] points while demo was there.
    Returns [{"time": t, "from": r1, "to": r2}, ...], newest first.
    """
    points = sorted(
        (float(t), series["metric"].get("region"))
        for series in result
        for t, _ in series.get("values", [])
        if series["metric"].get("region") in Region
    )
    moves, previous = [], None
    for t, region in points:
        if previous is not None and region != previous:
            moves.append({"time": t, "from": previous, "to": region})
        previous = region
    return list(reversed(moves))


DEFAULT_MAP_POINTS = {
    "west": {"name": "France", "lat": 48.86, "lon": 2.35, "shape": "fr"},
    "central": {"name": "Germany", "lat": 50.11, "lon": 8.68, "shape": "de"},
    "south": {"name": "Spain", "lat": 40.42, "lon": -3.70, "shape": "es"},
}


def parse_map_points(raw: str | None) -> dict[Region, dict]:
    """MAP_POINTS env (JSON) -> map point per region; defaults when empty."""
    data = json.loads(raw) if raw else DEFAULT_MAP_POINTS
    return {Region(name): point for name, point in data.items() if name in Region}


class Highlight(StrEnum):
    """The part of the showcase page a demo step points at (ids in static/index.html)."""

    SCORES = "regions"
    MAP = "map"
    DECISION = "reason"
    HISTORY = "history"


def tour_steps(current: Region | None) -> list[dict]:
    """The steps of Enter demo (README -> Demo mode). Region A is one demo does not run in now
    and B the third one, so both move steps really move."""
    here = current or Region.WEST
    a, b = [r for r in Region if r != here]
    if current is None:  # unknown start: still visit two different regions
        a, b = Region.SOUTH, Region.WEST
    steps = [
        (Highlight.SCORES, Scenario.LIVE, "Live grid data",
         "Live carbon and price for 3 regions. Lower score is better."),
        (Highlight.MAP, Scenario(f"{a}-clean"), f"{a.title()} gets clean power",
         f"{a.title()} is now cleanest. Waves: batch work first, login and attendance last."),
        (Highlight.DECISION, Scenario.CLOSE_CALL, "A close call",
         "Another region is only a bit better. No move: no flapping."),
        (Highlight.MAP, Scenario(f"{b}-clean"), f"{b.title()} gets clean power",
         f"Now {b.title()} is cleanest. The services follow."),
        (Highlight.SCORES, Scenario.PRICE_SPIKE, "A price spike",
         "Price counts 30 %. A price spike alone may not move them."),
        (Highlight.HISTORY, Scenario.LIVE, "Every move is recorded",
         "The history shows each move. Back to live data."),
    ]  # fmt: skip
    return [
        {"number": n, "highlight": h, "scenario": s, "title": title, "text": text}
        for n, (h, s, title, text) in enumerate(steps, start=1)
    ]
