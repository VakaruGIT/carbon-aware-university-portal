import re

import pytest

from helm import DEPLOY, SERVICE_MONITOR_API, of_kind, pod_spec, render

CHART = "teacher-ui"
NGINX_CONF = DEPLOY.parent / "services" / "teacher-ui" / "nginx.conf"


@pytest.fixture(scope="module")
def objects() -> list[dict]:
    return render(CHART)


def deployment(objects) -> dict:
    (item,) = of_kind(objects, "Deployment")
    return item


def container(objects) -> dict:
    return pod_spec(deployment(objects))["containers"][0]


def test_stateless_ui_is_carbon_aware_with_two_replicas(objects):
    """A static UI can move between regions; two pods so a move has no downtime."""
    item = deployment(objects)
    assert item["metadata"]["labels"]["carbon-aware"] == "true"
    assert item["spec"]["replicas"] >= 2
    assert item["spec"]["strategy"]["rollingUpdate"]["maxUnavailable"] == 0


def test_ui_has_no_secrets_and_no_environment(objects):
    """Rule 8: the UI holds no password or key; it needs no settings at runtime."""
    assert "env" not in container(objects)
    assert "Secret" not in {o["kind"] for o in objects}


def test_nginx_runs_as_the_unprivileged_user_with_a_read_only_filesystem(objects):
    spec = pod_spec(deployment(objects))
    assert spec["securityContext"]["runAsNonRoot"] is True
    assert spec["securityContext"]["runAsUser"] == 101
    assert spec["automountServiceAccountToken"] is False
    item = container(objects)
    assert item["securityContext"]["readOnlyRootFilesystem"] is True
    assert {m["mountPath"] for m in item["volumeMounts"]} == {"/tmp"}  # the only writable path


def test_probes_use_the_health_route_of_nginx(objects):
    item = container(objects)
    assert item["readinessProbe"]["httpGet"]["path"] == "/health"
    assert item["livenessProbe"]["httpGet"]["path"] == "/health"


def test_ui_is_the_documented_exception_to_the_metrics_rule():
    """Decision 022: web UIs expose /health only, so there is no ServiceMonitor."""
    assert of_kind(render(CHART, "--api-versions", SERVICE_MONITOR_API), "ServiceMonitor") == []


def test_ingress_host_is_teacher_localhost(objects):
    (ingress,) = of_kind(objects, "Ingress")
    assert [rule["host"] for rule in ingress["spec"]["rules"]] == ["teacher.localhost"]


def nginx_locations() -> dict[str, str]:
    """Map each `location` of nginx.conf to the text of its block (no nested blocks there)."""
    text = NGINX_CONF.read_text(encoding="utf-8")
    return {
        match.group(1).strip(): match.group(2)
        for match in re.finditer(r"location\s+([^{]+)\{([^}]*)\}", text)
    }


def test_nginx_forwards_only_the_four_auth_routes_to_auth_service():
    """Admin routes (/users), /docs and /metrics of auth-service must stay unreachable."""
    proxied = {
        location: re.search(r"proxy_pass\s+(\S+);", body).group(1)
        for location, body in nginx_locations().items()
        if "proxy_pass" in body
    }
    assert proxied == {
        f"= /api/auth/{name}": f"http://auth-service:8000/{name}"
        for name in ("login", "refresh", "logout", "me")
    }
    assert "return 404" in nginx_locations()["/api/auth/"]


def test_nginx_sends_the_security_headers_and_hides_its_version():
    text = NGINX_CONF.read_text(encoding="utf-8")
    assert "Content-Security-Policy \"default-src 'self'\"" in text
    assert 'X-Content-Type-Options "nosniff"' in text
    assert "server_tokens off" in text
    assert "= /health" in nginx_locations()
