"""Talk to the Kubernetes API: find carbon-aware Deployments, move one.

Parsing and patch building are pure functions (tested without a cluster). The Cluster
class only passes them to the API. RBAC needed: get/list/patch deployments.
"""

from dataclasses import dataclass

from kubernetes import client, config

from app.decide import MoveClass, Region

CARBON_AWARE_SELECTOR = "carbon-aware=true"
REGION_LABEL = "region"
CLASS_LABEL = "carbon-aware/class"  # decision 045; no label = standard
MOVED_AT = "carbon-portal/moved-at"  # unix seconds of the last move
MOVED_FROM = "carbon-portal/moved-from"  # region before the last move


@dataclass(frozen=True)
class Workload:
    name: str
    region: Region | None  # region it is pinned to (None = not placed yet)
    last_move: float | None  # unix seconds (None = never moved)
    move_class: MoveClass = MoveClass.STANDARD
    rolling: bool = False  # a rollout is still running (decision 045: the next wave waits)


def is_rolling(deployment: dict) -> bool:
    """True while Kubernetes has not finished rolling out the current spec."""
    meta = deployment.get("metadata") or {}
    status = deployment.get("status") or {}
    wanted = (deployment.get("spec") or {}).get("replicas", 1)
    if status.get("observedGeneration", 0) < meta.get("generation", 0):
        return True  # the controller has not seen the last patch yet
    return (
        (status.get("updatedReplicas") or 0) < wanted
        or (status.get("availableReplicas") or 0) < wanted
        or (status.get("replicas") or 0) > wanted  # old pods still terminating
    )


def parse_workload(deployment: dict) -> Workload:
    """Read name, pinned region and last move time from a Deployment (camelCase dict)."""
    meta = deployment.get("metadata") or {}
    annotations = meta.get("annotations") or {}

    region = None
    terms = (
        deployment.get("spec", {})
        .get("template", {})
        .get("spec", {})
        .get("affinity", {})
        .get("nodeAffinity", {})
        .get("requiredDuringSchedulingIgnoredDuringExecution", {})
        .get("nodeSelectorTerms", [])
    )
    for term in terms:
        for expr in term.get("matchExpressions") or []:
            values = expr.get("values") or []
            if (
                expr.get("key") == REGION_LABEL
                and expr.get("operator") == "In"
                and len(values) == 1
            ):
                region = Region(values[0]) if values[0] in Region else None

    try:
        last_move = float(annotations[MOVED_AT])
    except (KeyError, ValueError):
        last_move = None

    labels = meta.get("labels") or {}
    raw_class = labels.get(CLASS_LABEL, MoveClass.STANDARD)
    move_class = MoveClass(raw_class) if raw_class in MoveClass else MoveClass.STANDARD

    return Workload(
        name=meta["name"],
        region=region,
        last_move=last_move,
        move_class=move_class,
        rolling=is_rolling(deployment),
    )


def build_move_patch(target: Region, current: Region | None, now: float) -> dict:
    """Patch that pins a Deployment to `target`. Kubernetes then rolls the pods over."""
    return {
        "metadata": {
            "annotations": {
                MOVED_AT: str(int(now)),
                MOVED_FROM: str(current) if current else "",
            }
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
                                            {
                                                "key": REGION_LABEL,
                                                "operator": "In",
                                                "values": [str(target)],
                                            }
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


class Cluster:
    def __init__(self, namespace: str, api: client.AppsV1Api | None = None) -> None:
        if api is None:
            try:
                config.load_incluster_config()  # running in a pod
            except config.ConfigException:
                config.load_kube_config()  # running on a PC (kubeconfig)
            api = client.AppsV1Api()
        self._api = api
        self._namespace = namespace
        self._to_dict = client.ApiClient().sanitize_for_serialization

    def carbon_aware(self) -> list[Workload]:
        """Deployments labeled carbon-aware=true in our namespace."""
        result = self._api.list_namespaced_deployment(
            self._namespace, label_selector=CARBON_AWARE_SELECTOR
        )
        return [parse_workload(self._to_dict(d)) for d in result.items]

    def move(self, name: str, target: Region, current: Region | None, now: float) -> None:
        self._api.patch_namespaced_deployment(
            name, self._namespace, build_move_patch(target, current, now)
        )
