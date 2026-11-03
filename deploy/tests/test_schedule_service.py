import pytest

from helm import of_kind, pod_spec, render, secret_refs

CHART = "schedule-service"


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


def test_stateless_service_is_carbon_aware_with_two_replicas(objects):
    """Stateless, so the region-scheduler may move it; two pods so a move has no downtime."""
    item = deployment(objects)
    assert item["metadata"]["labels"]["carbon-aware"] == "true"
    assert item["spec"]["replicas"] >= 2
    assert item["spec"]["strategy"]["rollingUpdate"]["maxUnavailable"] == 0


def test_service_reads_only_its_own_database_secret(objects):
    """Rule 2: a service never gets another service's password."""
    assert secret_refs(deployment(objects)) == {"postgres-schedule"}
    assert secret_refs(migrate_job(objects)) == {"postgres-schedule", "auth-admin"}  # seed login


def test_password_is_not_written_into_the_url(objects):
    env = {e["name"]: e for e in container(deployment(objects))["env"]}
    assert "$(DB_PASSWORD)" in env["DATABASE_URL"]["value"]
    assert env["DB_PASSWORD"]["valueFrom"]["secretKeyRef"]["key"] == "password"


def test_readiness_follows_the_database_but_liveness_does_not(objects):
    """An outage must stop traffic, not restart every pod."""
    item = container(deployment(objects))
    assert item["readinessProbe"]["httpGet"]["path"] == "/ready"
    assert item["livenessProbe"]["httpGet"]["path"] == "/health"


def test_migrations_run_as_a_hook_before_the_new_pods(objects):
    job = migrate_job(objects)
    hooks = job["metadata"]["annotations"]["helm.sh/hook"].split(",")
    assert set(hooks) == {"pre-install", "pre-upgrade"}
    assert pod_spec(job)["nodeSelector"] == {"role": "platform"}

    script = container(job)["command"][2]
    assert script.index("alembic upgrade head") < script.index("python -m app.seed")


def test_demo_data_can_be_switched_off():
    job = of_kind(render(CHART, "--set", "seed.enabled=false"), "Job")[0]
    script = container(job)["command"][2]
    assert "alembic upgrade head" in script
    assert "app.seed" not in script


def test_pods_do_not_get_a_kubernetes_api_token(objects):
    """Nothing here talks to the Kubernetes API, so the pods get no token (least privilege)."""
    for workload in (deployment(objects), migrate_job(objects)):
        assert pod_spec(workload)["automountServiceAccountToken"] is False


def test_migration_job_cannot_hang_a_release(objects):
    job = migrate_job(objects)
    assert 0 < job["spec"]["activeDeadlineSeconds"] <= 900
    assert container(job)["resources"]["limits"]["memory"]


def test_teacher_check_points_at_people_service_and_has_a_timeout(objects):
    """Decision 021: the URL and a short timeout are settings, so a slow people-service
    cannot hang class writes."""
    for workload in (deployment(objects), migrate_job(objects)):
        env = {e["name"]: e.get("value") for e in container(workload)["env"]}
        assert env["PEOPLE_SERVICE_URL"] == "http://people-service:8000"
        assert 0 < float(env["PEOPLE_TIMEOUT"]) <= 5


def test_placement_is_left_to_the_region_scheduler(objects):
    """Rule 6: the chart sets no affinity / nodeSelector on the carbon-aware Deployment."""
    spec = pod_spec(deployment(objects))
    assert "affinity" not in spec and "nodeSelector" not in spec


def test_admin_login_is_only_in_the_seed_job_and_optional(objects):
    """Decision 024: the service pods never see the admin password; a missing Secret must not
    block the release (the classes are skipped instead)."""
    names = {e["name"] for e in container(deployment(objects))["env"]}
    assert not names & {"AUTH_ADMIN_EMAIL", "AUTH_ADMIN_PASSWORD"}
    env = {e["name"]: e for e in container(migrate_job(objects))["env"]}
    for name in ("AUTH_ADMIN_EMAIL", "AUTH_ADMIN_PASSWORD"):
        assert env[name]["valueFrom"]["secretKeyRef"]["optional"] is True


def test_service_knows_where_auth_service_is(objects):
    env = {e["name"]: e.get("value") for e in container(deployment(objects))["env"]}
    assert env["AUTH_SERVICE_URL"] == "http://auth-service:8000"
