"""The role UIs (decisions 022, 025, 026): charts, nginx config, and the copies staying equal."""

import json
import re
from pathlib import Path

import pytest
import yaml

from helm import CHARTS_DIR, DEPLOY, SERVICE_MONITOR_API, of_kind, pod_spec, render

SERVICES_DIR = DEPLOY.parent / "services"
# Role UI -> its host.
UIS = {
    "teacher-ui": "teacher.localhost",
    "student-ui": "student.localhost",
    "admin-ui": "admin.localhost",  # decision 043
}
REFERENCE = "teacher-ui"  # every other UI is a copy of this one (decision 026)
ROLE_FILE = "src/portal.ts"  # role settings (decision 026)
# Decision 035: these may differ per UI (its pages and its menu); everything else is identical.
PER_UI_FILES = {ROLE_FILE, "src/nav.ts"}
PER_UI_DIRS = ("src/pages/", "tests/pages/")


def per_ui(name: str) -> bool:
    return name in PER_UI_FILES or name.startswith(PER_UI_DIRS)


NPM_FILES = ("package.json", "package-lock.json")  # may differ in name and description only
IGNORED_DIRS = {"node_modules", "dist", ".vite"}


@pytest.fixture(scope="module", params=list(UIS))
def ui(request) -> str:
    return request.param


@pytest.fixture(scope="module")
def objects(ui) -> list[dict]:
    return render(ui)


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


def test_ui_is_the_documented_exception_to_the_metrics_rule(ui):
    """Decision 022: web UIs expose /health only, so there is no ServiceMonitor."""
    assert of_kind(render(ui, "--api-versions", SERVICE_MONITOR_API), "ServiceMonitor") == []


def test_ingress_host_is_the_ui_host(ui, objects):
    (ingress,) = of_kind(objects, "Ingress")
    assert [rule["host"] for rule in ingress["spec"]["rules"]] == [UIS[ui]]


def test_phone_hosts_are_extra_rules_of_the_same_ingress(ui):
    """Decision 040: `make phone` adds host names; the normal host stays first."""
    extra = f"{UIS[ui].split('.')[0]}.192-168-1-23.sslip.io"
    (ingress,) = of_kind(render(ui, "--set", "ingress.extraHosts={" + extra + "}"), "Ingress")
    assert [rule["host"] for rule in ingress["spec"]["rules"]] == [UIS[ui], extra]


def test_ui_is_served_over_https_only_and_its_host_is_in_the_gateway(objects):
    """Decision 025: the UI router listens on websecure only; plain HTTP for the host and its
    /api routes come from the gateway chart, which must list the same host."""
    (ingress,) = of_kind(objects, "Ingress")
    notes = ingress["metadata"]["annotations"]
    assert notes["traefik.ingress.kubernetes.io/router.entrypoints"] == "websecure"
    assert notes["traefik.ingress.kubernetes.io/router.tls"] == "true"
    gateway = yaml.safe_load((CHARTS_DIR / "gateway" / "values.yaml").read_text(encoding="utf-8"))
    assert ingress["spec"]["rules"][0]["host"] in gateway["hosts"]


def test_every_ui_host_of_the_gateway_has_a_ui():
    gateway = yaml.safe_load((CHARTS_DIR / "gateway" / "values.yaml").read_text(encoding="utf-8"))
    assert sorted(gateway["hosts"]) == sorted(UIS.values())


def nginx_text(ui: str) -> str:
    return (SERVICES_DIR / ui / "nginx.conf").read_text(encoding="utf-8")


def nginx_locations(ui: str) -> dict[str, str]:
    """Map each `location` of nginx.conf to the text of its block (no nested blocks there)."""
    return {
        match.group(1).strip(): match.group(2)
        for match in re.finditer(r"location\s+([^{]+)\{([^}]*)\}", nginx_text(ui))
    }


def test_nginx_forwards_nothing_the_gateway_routes_the_apis(ui):
    """Decision 025 removed the proxy: nginx serves static files only, no service name in it."""
    text = nginx_text(ui)
    assert "proxy_pass" not in text
    assert "auth-service" not in text


def test_security_headers_are_sent_on_every_answer_including_errors(ui):
    """`always` keeps them on 404 and 502 answers; the file is included in the server and in each
    location that has its own add_header (a location's add_header replaces the server's)."""
    headers = (SERVICES_DIR / ui / "security-headers.conf").read_text(encoding="utf-8")
    for name in ("Content-Security-Policy", "X-Frame-Options", "X-Content-Type-Options"):
        line = next(row for row in headers.splitlines() if row.startswith(f"add_header {name} "))
        assert line.rstrip().endswith("always;"), line
    assert "frame-ancestors 'none'" in headers and "default-src 'self'" in headers
    assert 'X-Frame-Options "DENY"' in headers and 'X-Content-Type-Options "nosniff"' in headers

    text = nginx_text(ui)
    assert "server_tokens off" in text
    # the server-level include covers index.html and the 404 answers
    assert "security-headers.conf" in text[: text.index("location")]
    for location, body in nginx_locations(ui).items():
        if "add_header" in body:
            assert "security-headers.conf" in body, f"{location} would lose the security headers"


def test_unknown_api_paths_and_missing_assets_are_404(ui):
    """An /api path the gateway does not route must not get the app page with 200."""
    locations = nginx_locations(ui)
    assert "return 404" in locations["= /api"]
    assert "return 404" in locations["/api/"]
    assert "=404" in locations["/assets/"]
    assert "= /health" in locations


# --- decision 026: the UIs are copies; only src/portal.ts and the npm name differ ---


def source_files(ui: str) -> set[str]:
    """Paths of the UI's own files, relative to its folder (no build output, no README)."""
    root = SERVICES_DIR / ui
    return {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file()
        and not IGNORED_DIRS.intersection(path.relative_to(root).parts)
        and path.name != "README.md"
    }


def npm_without_name(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    data.pop("name", None)
    data.pop("description", None)
    data.get("packages", {}).get("", {}).pop("name", None)  # package-lock.json root entry
    return data


@pytest.mark.parametrize("copy", [u for u in UIS if u != REFERENCE])
def test_role_uis_are_copies_except_the_role_file(copy):
    reference, other = SERVICES_DIR / REFERENCE, SERVICES_DIR / copy
    shared = {name for name in source_files(REFERENCE) if not per_ui(name)}
    assert shared == {name for name in source_files(copy) if not per_ui(name)}, (
        "a shared file exists in one UI only"
    )
    for name in sorted(shared):
        if name in NPM_FILES:
            assert npm_without_name(reference / name) == npm_without_name(other / name), name
        else:
            assert (reference / name).read_bytes() == (other / name).read_bytes(), (
                f"{name} differs between {REFERENCE} and {copy}: change both (decisions 026, 035)"
            )


@pytest.mark.parametrize("ui", list(UIS))
def test_every_ui_has_its_menu(ui):
    """App.tsx (shared) reads the pages of the UI from src/nav.ts (decision 035)."""
    nav = (SERVICES_DIR / ui / "src" / "nav.ts").read_text(encoding="utf-8")
    assert "export const NAV: NavItem[]" in nav


@pytest.mark.parametrize("ui", list(UIS))
def test_role_file_names_the_ui_role(ui):
    """portal.ts of `<role>-ui` sets role `<role>` and its own storage key."""
    role = ui.removesuffix("-ui")
    text = (SERVICES_DIR / ui / ROLE_FILE).read_text(encoding="utf-8")
    assert f'role: "{role}" as Role' in text
    assert f'storageKey: "{ui}.refresh_token"' in text
