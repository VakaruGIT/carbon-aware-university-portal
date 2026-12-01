"""Which services the showcase map shows, where, and who talks to whom. No I/O.

Carbon-aware services come from the region-scheduler (they move with their region).
Platform services sit around the platform hub (Vienna). Add a new service by adding one
entry to PLATFORM_SERVICES or KINDS; carbon-aware ones appear automatically.
"""

import math
from dataclasses import dataclass
from enum import StrEnum

from app.showcase import Region


class Kind(StrEnum):
    """Decides the icon on the map."""

    WEB = "web"
    DATABASE = "database"
    SCHEDULER = "scheduler"
    DATA = "data"
    MONITORING = "monitoring"
    EXTERNAL = "external"
    GATEWAY = "gateway"


PLATFORM_HUB = {"name": "Platform node", "lat": 48.21, "lon": 16.37}  # Vienna
ENERGY_CHARTS = {"lat": 47.99, "lon": 7.85}  # Fraunhofer ISE, Freiburg

# Kind of carbon-aware services (they are listed by the scheduler, not here).
# Unknown carbon-aware services are shown as WEB.
KINDS: dict[str, Kind] = {"demo": Kind.WEB}

# Platform services: never moved. (name, kind, needs the monitoring stack)
PLATFORM_SERVICES: list[tuple[str, Kind, bool]] = [
    ("carbon-service", Kind.DATA, False),
    ("region-scheduler", Kind.SCHEDULER, False),
    ("prometheus", Kind.MONITORING, True),
    ("grafana", Kind.MONITORING, True),
    ("postgres", Kind.DATABASE, False),
    ("tempo", Kind.MONITORING, True),
]

# Every request from outside enters here. It has no fixed node, so it gets a place off the regions.
GATEWAY = {"name": "traefik", "lat": 46.2, "lon": -9.0}
# No scrape line: web UIs have /health only (decision 022), the others would be noise.
NOT_SCRAPED = {"prometheus", "grafana", "postgres", "tempo", "traefik", "energy-charts"}
NOT_SCRAPED |= {"admin-ui", "student-ui", "teacher-ui"}

# (from, to, label) — "from" calls "to"
LINKS: list[tuple[str, str, str]] = [
    ("carbon-service", "energy-charts", "fetches live grid data every 15 min"),
    ("region-scheduler", "carbon-service", "GET /regions every 60 s"),
    ("grafana", "prometheus", "dashboards query metrics"),
    ("grafana", "tempo", "shows traces"),
    ("attendance-service", "postgres", "check-ins"),
]
# Outside host names that Traefik serves.
GATEWAY_TARGETS = ["admin-ui", "demo", "grafana", "student-ui", "teacher-ui"]
SCHEDULER_LINK = "moves it (patches nodeAffinity)"
SCRAPE_LINK = "scrapes /metrics"


@dataclass(frozen=True)
class Service:
    name: str
    kind: Kind
    lat: float
    lon: float
    where: str  # region name, "platform", "entry" or "external"
    moves: bool


def _ring(lat: float, lon: float, count: int, radius: float) -> list[tuple[float, float]]:
    """Spread `count` icons on a small circle around a point (degrees)."""
    if count == 1:
        return [(lat - radius, lon)]
    return [
        (
            lat + radius * math.cos(2 * math.pi * i / count),
            lon + radius * 1.4 * math.sin(2 * math.pi * i / count),
        )
        for i in range(count)
    ]


def build_services(
    carbon_aware: dict[str, Region | None],
    map_points: dict[Region, dict],
    monitoring: bool,
) -> list[Service]:
    """carbon_aware: deployment -> current region (from the scheduler's /status)."""
    services: list[Service] = []

    by_region: dict[Region, list[str]] = {}
    for name, region in sorted(carbon_aware.items()):
        if region in map_points:
            by_region.setdefault(region, []).append(name)
    for region, names in by_region.items():
        point = map_points[region]
        for name, (lat, lon) in zip(
            names, _ring(point["lat"], point["lon"], len(names), 1.1), strict=True
        ):
            services.append(Service(name, KINDS.get(name, Kind.WEB), lat, lon, str(region), True))

    platform = [
        (n, k) for n, k, needs_monitoring in PLATFORM_SERVICES if monitoring or not needs_monitoring
    ]
    ring = _ring(PLATFORM_HUB["lat"], PLATFORM_HUB["lon"], len(platform), 1.2)
    for (name, kind), (lat, lon) in zip(platform, ring, strict=True):
        services.append(Service(name, kind, lat, lon, "platform", False))

    services.append(
        Service(GATEWAY["name"], Kind.GATEWAY, GATEWAY["lat"], GATEWAY["lon"], "entry", False)
    )
    services.append(
        Service(
            "energy-charts",
            Kind.EXTERNAL,
            ENERGY_CHARTS["lat"],
            ENERGY_CHARTS["lon"],
            "external",
            False,
        )
    )
    return services


def build_links(services: list[Service]) -> list[dict]:
    """Lines between services that exist. faint = Prometheus scrape lines."""
    names = {s.name for s in services}
    links = [
        {"from": a, "to": b, "label": label, "faint": False}
        for a, b, label in LINKS
        if {a, b} <= names
    ]
    for name in GATEWAY_TARGETS:
        if name in names:
            links.append(
                {
                    "from": GATEWAY["name"],
                    "to": name,
                    "label": "requests from outside",
                    "faint": True,
                }
            )
    for s in services:
        if s.moves and "region-scheduler" in names:
            links.append(
                {"from": "region-scheduler", "to": s.name, "label": SCHEDULER_LINK, "faint": False}
            )
    if "prometheus" in names:
        for s in services:
            if s.name not in NOT_SCRAPED:
                links.append(
                    {"from": "prometheus", "to": s.name, "label": SCRAPE_LINK, "faint": True}
                )
    return links
