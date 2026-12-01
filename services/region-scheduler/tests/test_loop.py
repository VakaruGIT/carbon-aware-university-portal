from app.cluster import Workload
from app.decide import MoveClass, Region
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


def scheduler(cluster, fetch=lambda: REGIONS, max_moves=2):
    return Scheduler(cluster, fetch, max_moves=max_moves, clock=lambda: 10_000.0)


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


# --- decision 045: move classes and staggered moves ---

STANDARD, FLEXIBLE, CAREFUL = MoveClass.STANDARD, MoveClass.FLEXIBLE, MoveClass.CAREFUL


def test_at_most_max_moves_per_round_flexible_first_careful_last():
    cluster = FakeCluster(
        [
            Workload("auth", Region.CENTRAL, None, CAREFUL),
            Workload("people", Region.CENTRAL, None, STANDARD),
            Workload("anomaly", Region.CENTRAL, None, FLEXIBLE),
            Workload("teacher-ui", Region.CENTRAL, None, STANDARD),
        ]
    )
    decisions = scheduler(cluster, max_moves=2).run_once()
    assert cluster.moves == [("people", Region.WEST), ("anomaly", Region.WEST)]  # list order
    assert decisions["auth"].reason.startswith("waiting: 2 moves this round")
    assert decisions["teacher-ui"].target is None


def test_the_largest_gap_moves_first_within_a_class():
    regions = {
        "best_region": "west",
        "regions": [
            {"region": "west", "score": 0.0},
            {"region": "central", "score": 1.0},
            {"region": "south", "score": 0.5},
        ],
    }
    cluster = FakeCluster(
        [Workload("near", Region.SOUTH, None), Workload("far", Region.CENTRAL, None)]
    )
    scheduler(cluster, lambda: regions, max_moves=1).run_once()
    assert cluster.moves == [("far", Region.WEST)]


def test_nothing_moves_while_a_rollout_is_running():
    cluster = FakeCluster(
        [
            Workload("anomaly", Region.WEST, None, FLEXIBLE, rolling=True),  # last wave
            Workload("people", Region.CENTRAL, None),
        ]
    )
    decisions = scheduler(cluster).run_once()
    assert cluster.moves == []
    assert decisions["people"].reason == "waiting: anomaly is still rolling out"


def test_a_rollout_alone_does_not_block_when_nothing_wants_to_move():
    cluster = FakeCluster([Workload("anomaly", Region.WEST, None, FLEXIBLE, rolling=True)])
    decisions = scheduler(cluster).run_once()
    assert decisions["anomaly"].reason.startswith("already in best region")


def test_classes_have_their_own_gap():
    """Gap 0.1 (south -> west): flexible moves (needs 0.075), standard stays (0.15)."""
    cluster = FakeCluster(
        [
            Workload("anomaly", Region.SOUTH, None, FLEXIBLE),
            Workload("people", Region.SOUTH, None, STANDARD),
        ]
    )
    scheduler(cluster).run_once()
    assert cluster.moves == [("anomaly", Region.WEST)]


def test_careful_waits_three_times_longer():
    """Moved 1000 s ago: standard (600 s) may move again, careful (1800 s) may not."""
    cluster = FakeCluster(
        [
            Workload("auth", Region.CENTRAL, 9_000.0, CAREFUL),
            Workload("people", Region.CENTRAL, 9_000.0, STANDARD),
        ]
    )
    scheduler(cluster).run_once()
    assert cluster.moves == [("people", Region.WEST)]
