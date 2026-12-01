from types import SimpleNamespace

from app.cluster import Cluster, build_move_patch, is_rolling, parse_workload
from app.decide import MoveClass, Region


def deployment(name="demo", region=None, moved_at=None):
    spec = {}
    if region is not None:
        expr = {"key": "region", "operator": "In", "values": [region]}
        terms = {"nodeSelectorTerms": [{"matchExpressions": [expr]}]}
        spec = {
            "affinity": {"nodeAffinity": {"requiredDuringSchedulingIgnoredDuringExecution": terms}}
        }
    annotations = {"carbon-portal/moved-at": moved_at} if moved_at else {}
    return {
        "metadata": {"name": name, "annotations": annotations},
        "spec": {"template": {"spec": spec}},
    }


def test_parse_not_placed_yet():
    w = parse_workload(deployment())
    assert (w.name, w.region, w.last_move) == ("demo", None, None)


def test_parse_region_and_last_move():
    w = parse_workload(deployment(region="south", moved_at="1000"))
    assert (w.region, w.last_move) == (Region.SOUTH, 1000.0)


def test_parse_unknown_region_is_not_placed():
    assert parse_workload(deployment(region="mars")).region is None


def test_move_patch_is_exact():
    assert build_move_patch(Region.WEST, Region.SOUTH, 1234.9) == {
        "metadata": {
            "annotations": {"carbon-portal/moved-at": "1234", "carbon-portal/moved-from": "south"}
        },
        "spec": {
            "template": {
                "spec": {
                    "affinity": {
                        "nodeAffinity": {
                            "requiredDuringSchedulingIgnoredDuringExecution": {
                                "nodeSelectorTerms": [
                                    {
                                        "matchExpressions": [
                                            {"key": "region", "operator": "In", "values": ["west"]}
                                        ]
                                    }
                                ]
                            }
                        }
                    }
                }
            }
        },
    }


class FakeAppsApi:
    def __init__(self, items):
        self.items = items
        self.list_calls = []
        self.patches = []

    def list_namespaced_deployment(self, namespace, label_selector):
        self.list_calls.append((namespace, label_selector))
        return SimpleNamespace(items=self.items)

    def patch_namespaced_deployment(self, name, namespace, body):
        self.patches.append((name, namespace, body))


def test_only_carbon_aware_deployments_are_listed():
    api = FakeAppsApi([deployment(region="west")])
    workloads = Cluster("carbon-portal", api).carbon_aware()
    assert api.list_calls == [("carbon-portal", "carbon-aware=true")]
    assert [w.region for w in workloads] == [Region.WEST]


def test_move_patches_the_named_deployment():
    api = FakeAppsApi([])
    Cluster("carbon-portal", api).move("demo", Region.WEST, Region.SOUTH, 1000)
    name, namespace, body = api.patches[0]
    assert (name, namespace) == ("demo", "carbon-portal")
    assert body == build_move_patch(Region.WEST, Region.SOUTH, 1000)


def test_parse_move_class_from_the_label():
    d = deployment()
    d["metadata"]["labels"] = {"carbon-aware": "true", "carbon-aware/class": "careful"}
    assert parse_workload(d).move_class == MoveClass.CAREFUL


def test_missing_or_unknown_class_is_standard():
    d = deployment()
    assert parse_workload(d).move_class == MoveClass.STANDARD
    d["metadata"]["labels"] = {"carbon-aware/class": "turbo"}
    assert parse_workload(d).move_class == MoveClass.STANDARD


def rollout(generation=2, observed=2, replicas=2, updated=2, available=2, total=2):
    return {
        "metadata": {"name": "people", "generation": generation},
        "spec": {"replicas": replicas},
        "status": {
            "observedGeneration": observed,
            "updatedReplicas": updated,
            "availableReplicas": available,
            "replicas": total,
        },
    }


def test_rollout_done():
    assert is_rolling(rollout()) is False


def test_rollout_running():
    assert is_rolling(rollout(observed=1)) is True  # patch not seen yet
    assert is_rolling(rollout(updated=1)) is True  # new pods not all created
    assert is_rolling(rollout(available=1)) is True  # new pod not Ready (e.g. Pending)
    assert is_rolling(rollout(total=3)) is True  # old pod still terminating
