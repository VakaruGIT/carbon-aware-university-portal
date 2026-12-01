"""attendance-service chart: one carbon-aware Deployment with a PDB (decision 055) and the
Secrets of decision 038."""

import pytest

from helm import of_kind, pod_spec, render, secret_refs

CHART = "attendance-service"
NAME = "app.kubernetes.io/name"
INSTANCE = "app.kubernetes.io/instance"
COMPONENT = "app.kubernetes.io/component"


@pytest.fixture(scope="module")
def objects() -> list[dict]:
    return render(CHART)


def deployments(objects) -> dict[str, dict]:
    return {d["metadata"]["name"]: d for d in of_kind(objects, "Deployment")}


def container(workload: dict) -> dict:
    return pod_spec(workload)["containers"][0]


def test_one_carbon_aware_deployment_left_to_the_region_scheduler(objects):
    """Decision 055: no anchor; rule 4: never fewer than 2 replicas, ready during a move."""
    items = deployments(objects)
    assert set(items) == {"attendance-service"}
    item = items["attendance-service"]
    assert item["metadata"]["labels"]["carbon-aware"] == "true"
    assert item["spec"]["replicas"] >= 2
    assert item["spec"]["strategy"]["rollingUpdate"] == {"maxUnavailable": 0, "maxSurge": 1}
    spec = pod_spec(item)
    assert "affinity" not in spec and "nodeSelector" not in spec  # rule 6


def test_selector_is_unchanged_and_service_and_pdb_cover_the_pods(objects):
    """A selector is immutable: changing it would break `helm upgrade` on a running cluster."""
    item = deployments(objects)["attendance-service"]
    selector = item["spec"]["selector"]["matchLabels"]
    assert selector[COMPONENT] == "mobile" and set(selector) == {NAME, INSTANCE, COMPONENT}
    labels = item["spec"]["template"]["metadata"]["labels"]
    (service,) = of_kind(objects, "Service")
    (pdb,) = of_kind(objects, "PodDisruptionBudget")
    for found in (selector, service["spec"]["selector"], pdb["spec"]["selector"]["matchLabels"]):
        assert found.items() <= labels.items()
    assert pdb["spec"]["minAvailable"] == 1


def test_secrets_are_only_its_database_and_its_qr_key(objects):
    """Rule 2 and rule 8: its own database password and its own HMAC key, nothing else."""
    for item in deployments(objects).values():
        assert secret_refs(item) == {"postgres-attendance", "attendance-qr-key"}
    (job,) = of_kind(objects, "Job")
    assert secret_refs(job) == {"postgres-attendance"}  # migrations need no QR key


def test_other_services_and_timings_are_settings(objects):
    env = {
        e["name"]: e.get("value")
        for e in container(deployments(objects)["attendance-service"])["env"]
    }
    assert env["SCHEDULE_SERVICE_URL"] == "http://schedule-service:8000"
    assert env["CURRICULUM_SERVICE_URL"] == "http://curriculum-service:8000"
    assert env["AUTH_SERVICE_URL"] == "http://auth-service:8000"
    assert 0 < float(env["SERVICE_TIMEOUT"]) <= 5
    assert (env["ROTATE_SECONDS"], env["SESSION_MINUTES"]) == ("10", "15")


def test_probes_and_migration_hook(objects):
    item = container(deployments(objects)["attendance-service"])
    assert item["readinessProbe"]["httpGet"]["path"] == "/ready"
    assert item["livenessProbe"]["httpGet"]["path"] == "/health"
    (job,) = of_kind(objects, "Job")
    hooks = job["metadata"]["annotations"]["helm.sh/hook"].split(",")
    assert set(hooks) == {"pre-install", "pre-upgrade"}
    assert pod_spec(job)["nodeSelector"] == {"role": "platform"}
    assert "alembic upgrade head" in container(job)["command"][2]


def test_pods_do_not_get_a_kubernetes_api_token(objects):
    for item in [*of_kind(objects, "Deployment"), *of_kind(objects, "Job")]:
        assert pod_spec(item)["automountServiceAccountToken"] is False


def test_history_import_is_off_unless_asked():
    """Decision 042: POST /history is open only while make seed runs."""

    def flag(*args) -> str:
        env = container(deployments(render("attendance-service", *args))["attendance-service"])
        return next(e["value"] for e in env["env"] if e["name"] == "ALLOW_HISTORY_IMPORT")

    assert flag() == "false"
    assert flag("--set", "historyImport=true") == "true"
