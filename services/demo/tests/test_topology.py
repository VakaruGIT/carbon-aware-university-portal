from app.showcase import DEFAULT_MAP_POINTS, Region, parse_map_points
from app.topology import PLATFORM_HUB, Kind, build_links, build_services

POINTS = parse_map_points(None)


def by_name(services):
    return {s.name: s for s in services}


def test_carbon_aware_services_sit_at_their_region_and_move():
    services = by_name(build_services({"demo": Region.SOUTH}, POINTS, monitoring=False))
    demo = services["demo"]
    assert (demo.where, demo.moves, demo.kind) == ("south", True, Kind.WEB)
    south = DEFAULT_MAP_POINTS["south"]
    assert abs(demo.lat - south["lat"]) < 2 and abs(demo.lon - south["lon"]) < 2


def test_unknown_carbon_aware_service_is_shown_as_web():
    services = by_name(build_services({"people": Region.WEST}, POINTS, monitoring=False))
    assert services["people"].kind == Kind.WEB


def test_platform_services_sit_around_the_vienna_hub():
    services = by_name(build_services({}, POINTS, monitoring=False))
    for name in ("carbon-service", "region-scheduler"):
        s = services[name]
        assert s.where == "platform" and not s.moves
        assert abs(s.lat - PLATFORM_HUB["lat"]) < 2 and abs(s.lon - PLATFORM_HUB["lon"]) < 2


def test_monitoring_services_only_when_monitoring_runs():
    assert "prometheus" not in by_name(build_services({}, POINTS, monitoring=False))
    assert "prometheus" in by_name(build_services({}, POINTS, monitoring=True))


def test_links_follow_the_data_flow():
    services = build_services({"demo": Region.WEST}, POINTS, monitoring=False)
    links = {(link["from"], link["to"]) for link in build_links(services)}
    assert ("carbon-service", "energy-charts") in links
    assert ("region-scheduler", "carbon-service") in links
    assert ("region-scheduler", "demo") in links
    assert not any(a == "prometheus" for a, _ in links)  # no monitoring -> no scrape lines


def test_prometheus_scrape_lines_are_faint_and_reach_every_internal_service():
    services = build_services({"demo": Region.WEST}, POINTS, monitoring=True)
    scrapes = [link for link in build_links(services) if link["from"] == "prometheus"]
    assert {link["to"] for link in scrapes} == {"demo", "carbon-service", "region-scheduler"}
    assert all(link["faint"] for link in scrapes)
