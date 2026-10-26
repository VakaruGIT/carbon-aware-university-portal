from app.cluster import Workload
from app.decide import Region
from app.loop import Scheduler, parse_regions

REGIONS = {
    "best_region": "west",
    "regions": [
        {"region": "west", "score": 0.0},
        {"region": "central", "score": 1.0},
        {"region": "south", "score": 0.1},
    ],
}


class FakeCluster:
    def __init__(self, workloads, fail_on=()):
        self.workloads = workloads
        self.fail_on = set(fail_on)
        self.moves = []

    def carbon_aware(self):
        return self.workloads

    def move(self, name, target, current, now):
        if name in self.fail_on:
            raise RuntimeError("API error")
        self.moves.append((name, target))


def scheduler(cluster, fetch=lambda: REGIONS):
    return Scheduler(cluster, fetch, clock=lambda: 10_000.0)


def test_carbon_service_down_means_no_moves():
    cluster = FakeCluster([Workload("demo", Region.CENTRAL, None)])

    def down():
        raise ConnectionError("carbon-service unreachable")

    assert scheduler(cluster, down).run_once() == {}
    assert cluster.moves == []


def test_moves_only_when_decide_says_so():
    cluster = FakeCluster(
        [
            Workload("new", None, None),  # first placement -> move
            Workload("far", Region.CENTRAL, None),  # clear win -> move
            Workload("near", Region.SOUTH, None),  # gap 0.1 < 0.15 -> stay
        ]
    )
    decisions = scheduler(cluster).run_once()
    assert cluster.moves == [("new", Region.WEST), ("far", Region.WEST)]
    assert decisions["near"].target is None


def test_last_regions_show_where_each_workload_is_after_the_round():
    cluster = FakeCluster(
        [Workload("far", Region.CENTRAL, None), Workload("near", Region.SOUTH, None)]
    )
    s = scheduler(cluster)
    s.run_once()
    assert s.last_regions == {"far": Region.WEST, "near": Region.SOUTH}


def test_failed_move_does_not_stop_the_others():
    cluster = FakeCluster(
        [Workload("broken", Region.CENTRAL, None), Workload("ok", Region.CENTRAL, None)],
        fail_on={"broken"},
    )
    decisions = scheduler(cluster).run_once()
    assert cluster.moves == [("ok", Region.WEST)]
    assert "failed" in decisions["broken"].reason


def test_parse_regions_skips_unknown_names():
    best, scores = parse_regions(
        {"best_region": "mars", "regions": [{"region": "mars", "score": 0}]}
    )
    assert best is None and scores == {}
