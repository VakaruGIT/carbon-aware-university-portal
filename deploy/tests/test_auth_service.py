"""auth-service chart: each pod gets only the secrets it needs (decision 019)."""

import pytest

from helm import of_kind, pod_spec, render, secret_refs

CHART = "auth-service"


@pytest.fixture(scope="module")
def objects() -> list[dict]:
    return render(CHART)


def deployment(objects) -> dict:
    (item,) = of_kind(objects, "Deployment")
    return item


def migrate_job(objects) -> dict:
    (job,) = of_kind(objects, "Job")
    return job


def container(workload: dict) -> dict:
    return pod_spec(workload)["containers"][0]


def secret_volumes(workload: dict) -> set[str]:
    return {
        volume["secret"]["secretName"]
        for volume in pod_spec(workload).get("volumes", [])
        if "secret" in volume
    }


def test_stateless_service_is_carbon_aware_with_two_replicas(objects):
    item = deployment(objects)
    assert item["metadata"]["labels"]["carbon-aware"] == "true"
    assert item["spec"]["replicas"] >= 2
    assert item["spec"]["strategy"]["rollingUpdate"]["maxUnavailable"] == 0


def test_service_pods_get_the_signing_key_as_a_read_only_file_and_no_admin_password(objects):
    """The private key is a file only the app can read, never an environment variable."""
    item = deployment(objects)
    assert secret_refs(item) == {"postgres-auth"}
    assert secret_volumes(item) == {"auth-signing-key"}

    (volume,) = pod_spec(item)["volumes"]
    assert volume["secret"]["defaultMode"] == 0o440
    (mount,) = container(item)["volumeMounts"]
    assert mount["readOnly"] is True
    env = {e["name"]: e.get("value") for e in container(item)["env"]}
    assert env["SIGNING_KEY_FILE"] == f"{mount['mountPath']}/private.pem"
    assert (
        pod_spec(item)["securityContext"]["fsGroup"]
        == pod_spec(item)["securityContext"]["runAsUser"]
    )


def test_only_the_migration_job_sees_the_first_admin_password_and_never_the_key(objects):
    job = migrate_job(objects)
    assert secret_refs(job) == {"postgres-auth", "auth-admin"}
    assert secret_volumes(job) == set()

    script = container(job)["command"][2]
    assert script.index("alembic upgrade head") < script.index("python -m app.bootstrap")
    hooks = job["metadata"]["annotations"]["helm.sh/hook"].split(",")
    assert set(hooks) == {"pre-install", "pre-upgrade"}


def test_readiness_follows_the_database_but_liveness_does_not(objects):
    item = container(deployment(objects))
    assert item["readinessProbe"]["httpGet"]["path"] == "/ready"
    assert item["livenessProbe"]["httpGet"]["path"] == "/health"


def test_pods_do_not_get_a_kubernetes_api_token(objects):
    for workload in (deployment(objects), migrate_job(objects)):
        assert pod_spec(workload)["automountServiceAccountToken"] is False
