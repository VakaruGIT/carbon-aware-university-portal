"""attendance-service chart: the critical-service pattern of decision 037 (anchor + carbon-aware
Deployment from one template, one Service, a PDB) and the Secrets of decision 038."""

import pytest

from helm import of_kind, pod_spec, render, secret_refs

CHART = "attendance-service"
NAME = "app.kubernetes.io/name"
COMPONENT = "app.kubernetes.io/component"


@pytest.fixture(scope="module")
def objects() -> list[dict]:
    return render(CHART)


def deployments(objects) -> dict[str, dict]:
    return {d["metadata"]["name"]: d for d in of_kind(objects, "Deployment")}


def container(workload: dict) -> dict:
    return pod_spec(workload)["containers"][0]


def test_two_deployments_from_one_template(objects):
    items = deployments(objects)
    assert set(items) == {"attendance-service", "attendance-service-anchor"}
    mobile, anchor = items["attendance-service"], items["attendance-service-anchor"]
    assert container(mobile) == container(anchor)  # image, env, probes cannot drift


def test_mobile_is_carbon_aware_and_left_to_the_region_scheduler(objects):
    mobile = deployments(objects)["attendance-service"]
    assert mobile["metadata"]["labels"]["carbon-aware"] == "true"
    assert mobile["spec"]["replicas"] >= 2
    assert mobile["spec"]["strategy"]["rollingUpdate"]["maxUnavailable"] == 0
    spec = pod_spec(mobile)
    assert "affinity" not in spec and "nodeSelector" not in spec  # rule 6


def test_anchor_is_one_pinned_replica_the_scheduler_never_sees(objects):
    anchor = deployments(objects)["attendance-service-anchor"]
    assert "carbon-aware" not in anchor["metadata"]["labels"]
    assert anchor["spec"]["replicas"] == 1
    assert anchor["spec"]["strategy"]["rollingUpdate"]["maxUnavailable"] == 0
    terms = pod_spec(anchor)["affinity"]["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]["nodeSelectorTerms"]
    assert terms == [
        {"matchExpressions": [{"key": "region", "operator": "In", "values": ["central"]}]}
    ]


def test_anchor_region_is_a_setting():
    """Rule 7: a region name from the values, never a country in code."""
    anchor = deployments(render(CHART, "--set", "anchor.region=south"))["attendance-service-anchor"]
    term = pod_spec(anchor)["affinity"]["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]["nodeSelectorTerms"][0]
    assert term["matchExpressions"][0]["values"] == ["south"]


def test_selectors_are_distinct_but_the_service_and_pdb_cover_both(objects):
    items = deployments(objects).values()
    selectors = [d["spec"]["selector"]["matchLabels"] for d in items]
    assert {s[COMPONENT] for s in selectors} == {"mobile", "anchor"}
    for item in items:  # each Deployment's pods match its own selector
        assert (
            item["spec"]["selector"]["matchLabels"].items()
            <= item["spec"]["template"]["metadata"]["labels"].items()
        )
    (service,) = of_kind(objects, "Service")
    (pdb,) = of_kind(objects, "PodDisruptionBudget")
    for selector in (service["spec"]["selector"], pdb["spec"]["selector"]["matchLabels"]):
        assert COMPONENT not in selector
        for item in items:
            assert selector.items() <= item["spec"]["template"]["metadata"]["labels"].items()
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
