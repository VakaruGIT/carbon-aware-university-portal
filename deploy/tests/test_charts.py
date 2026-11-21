import pytest

from helm import SERVICE_MONITOR_API, chart_names, of_kind, pod_spec, render, workloads

PLATFORM = {"role": "platform"}
# charts that expose /metrics (CLAUDE.md rule 3)
MONITORED = [
    "carbon-service",
    "demo",
    "region-scheduler",
    "people-service",
    "auth-service",
    "schedule-service",
    "curriculum-service",
    "attendance-service",
    "anomaly-service",
]


@pytest.mark.parametrize("chart", MONITORED)
def test_no_service_monitor_without_operator_crds(chart):
    """The chart must still install where the monitoring stack does not exist yet."""
    assert of_kind(render(chart), "ServiceMonitor") == []


@pytest.mark.parametrize("chart", MONITORED)
def test_service_monitor_matches_service(chart):
    objects = render(chart, "--api-versions", SERVICE_MONITOR_API)
    (monitor,) = of_kind(objects, "ServiceMonitor")
    (service,) = of_kind(objects, "Service")

    selector = monitor["spec"]["selector"]["matchLabels"]
    assert selector.items() <= service["metadata"]["labels"].items()

    (endpoint,) = monitor["spec"]["endpoints"]
    assert endpoint["path"] == "/metrics"
    assert endpoint["port"] in {p["name"] for p in service["spec"]["ports"]}


def is_anchor(workload: dict) -> bool:
    """The pinned Deployment of a critical service (decision 037)."""
    labels = workload["metadata"].get("labels", {})
    return (
        workload["kind"] == "Deployment" and labels.get("app.kubernetes.io/component") == "anchor"
    )


@pytest.mark.parametrize("chart", chart_names())
def test_deployment_placement(chart):
    """Rules 4-6: carbon-aware Deployments leave placement to the region-scheduler; the anchor of a
    critical service is pinned to one region (decision 037); everything else (StatefulSets, Jobs,
    other Deployments) stays on the platform node."""
    for workload in workloads(render(chart)):
        pod = pod_spec(workload)
        carbon_aware = workload["metadata"].get("labels", {}).get("carbon-aware") == "true"
        if carbon_aware:
            assert "affinity" not in pod
            assert "nodeSelector" not in pod
        elif is_anchor(workload):
            assert "nodeSelector" not in pod
            (term,) = pod["affinity"]["nodeAffinity"][
                "requiredDuringSchedulingIgnoredDuringExecution"
            ]["nodeSelectorTerms"]
            (expression,) = term["matchExpressions"]
            assert (expression["key"], expression["operator"]) == ("region", "In")
            assert len(expression["values"]) == 1
        else:
            assert pod.get("nodeSelector") == PLATFORM


@pytest.mark.parametrize(
    "chart", [c for c in chart_names() if c != "gateway" and of_kind(render(c), "Ingress")]
)
def test_ingress_points_at_the_chart_service(chart):
    """Every Ingress routes to a Service and port name of the same chart. The gateway routes to
    other charts' Services on purpose; test_gateway.py checks those."""
    objects = render(chart)
    services = {s["metadata"]["name"]: s for s in of_kind(objects, "Service")}
    for ingress in of_kind(objects, "Ingress"):
        for rule in ingress["spec"]["rules"]:
            assert rule["host"].endswith(".localhost")  # local only, see deploy/k3d/README.md
            for path in rule["http"]["paths"]:
                backend = path["backend"]["service"]
                service = services[backend["name"]]
                assert backend["port"]["name"] in {p["name"] for p in service["spec"]["ports"]}
