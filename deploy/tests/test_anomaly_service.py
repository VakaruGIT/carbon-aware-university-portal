"""anomaly-service chart (decision 042): carbon-aware, its own database, the admin login as a
mounted file, the Groq key optional."""

import pytest

from helm import of_kind, pod_spec, render, secret_refs

CHART = "anomaly-service"


@pytest.fixture(scope="module")
def objects() -> list[dict]:
    return render(CHART)


def deployment(objects) -> dict:
    (item,) = of_kind(objects, "Deployment")
    return item


def env_of(objects) -> dict[str, dict]:
    return {e["name"]: e for e in pod_spec(deployment(objects))["containers"][0]["env"]}


def test_carbon_aware_and_left_to_the_region_scheduler(objects):
    item = deployment(objects)
    assert item["metadata"]["labels"]["carbon-aware"] == "true"
    assert item["spec"]["strategy"]["rollingUpdate"]["maxUnavailable"] == 0
    pod = pod_spec(item)
    assert "affinity" not in pod and "nodeSelector" not in pod


def test_secrets_are_its_database_the_admin_login_and_the_optional_groq_key(objects):
    assert secret_refs(deployment(objects)) == {"postgres-anomaly", "auth-admin", "groq-api"}
    (job,) = of_kind(objects, "Job")
    assert secret_refs(job) == {"postgres-anomaly"}  # migrations need no login, no key
    groq = env_of(objects)["GROQ_API_KEY"]["valueFrom"]["secretKeyRef"]
    assert groq["optional"] is True  # no key: the service still starts (template reasons)


def test_admin_password_is_a_mounted_file_not_an_environment_value(objects):
    """`make seed SEED_PASSWORD=...` changes it; a mounted Secret follows without a restart."""
    env = env_of(objects)
    assert "AUTH_ADMIN_PASSWORD" not in env
    path = env["AUTH_ADMIN_PASSWORD_FILE"]["value"]
    pod = pod_spec(deployment(objects))
    (volume,) = [v for v in pod["volumes"] if "secret" in v]
    assert volume["secret"]["secretName"] == "auth-admin"
    assert volume["secret"]["items"] == [{"key": "password", "path": "password"}]
    mounts = pod["containers"][0]["volumeMounts"]
    mount = next(m for m in mounts if m["name"] == volume["name"])
    assert path == f"{mount['mountPath']}/password" and mount["readOnly"] is True


def test_scan_periods_and_model_are_settings(objects):
    env = {name: item.get("value") for name, item in env_of(objects).items()}
    assert (env["SCAN_EVERY_HOURS"], env["MAX_HOURS_WITHOUT_SCAN"]) == ("6", "24")  # decision 048
    assert env["REGION_SCHEDULER_URL"] == "http://region-scheduler:8000"  # decision 047
    assert env["GREEN_THRESHOLD"] == "200" and env["CONTAMINATION"] == "0.02"
    assert env["GROQ_MODEL"]
    assert env["ATTENDANCE_SERVICE_URL"] == "http://attendance-service:8000"
    assert env["CARBON_SERVICE_URL"] == "http://carbon-service:8000"


def test_pods_do_not_get_a_kubernetes_api_token(objects):
    for workload in [deployment(objects), *of_kind(objects, "Job")]:
        assert pod_spec(workload)["automountServiceAccountToken"] is False
