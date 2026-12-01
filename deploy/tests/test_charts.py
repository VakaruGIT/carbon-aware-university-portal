import pytest

from helm import DEPLOY, SERVICE_MONITOR_API, chart_names, of_kind, pod_spec, render, workloads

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


MOVE_CLASSES = {  # decision 045: batch work first, the login and the critical service last
    "anomaly-service": "flexible",
    "demo": "flexible",
    "auth-service": "careful",
    "attendance-service": "careful",
}


@pytest.mark.parametrize("chart", chart_names())
def test_move_class_of_carbon_aware_deployments(chart):
    """Every carbon-aware Deployment has a known move class; no label means standard."""
    for workload in workloads(render(chart)):
        labels = workload["metadata"].get("labels", {})
        if labels.get("carbon-aware") != "true":
            assert "carbon-aware/class" not in labels
            continue
        expected = MOVE_CLASSES.get(chart)
        assert labels.get("carbon-aware/class") == expected, chart


PYTHON_SERVICES = [
    "auth-service",
    "people-service",
    "curriculum-service",
    "schedule-service",
    "attendance-service",
    "anomaly-service",
    "carbon-service",
    "region-scheduler",
    "demo",
]


@pytest.mark.parametrize("chart", PYTHON_SERVICES)
def test_python_services_send_traces_to_tempo(chart):
    """Decision 049: every Python service gets the Tempo endpoint and its node name."""
    for workload in workloads(render(chart)):
        if workload["kind"] != "Deployment":
            continue
        env = {e["name"]: e for e in pod_spec(workload)["containers"][0]["env"]}
        assert env["OTEL_EXPORTER_OTLP_ENDPOINT"]["value"] == "http://tempo.monitoring:4318"
        assert env["NODE_NAME"]["valueFrom"]["fieldRef"]["fieldPath"] == "spec.nodeName"


def test_tracing_py_is_the_same_file_in_every_python_service():
    """Decision 049: one shared app/tracing.py, copied; each main.py calls it."""
    services = DEPLOY.parent / "services"
    copies = {s: (services / s / "app" / "tracing.py").read_text() for s in PYTHON_SERVICES}
    assert len(set(copies.values())) == 1, "app/tracing.py differs between services"
    for s in PYTHON_SERVICES:
        assert f'tracing.setup(app, "{s}")' in (services / s / "app" / "main.py").read_text(), s
