"""The gateway chart (decision 025): only the listed routes are public, HTTPS only."""

import re
from pathlib import Path

import pytest
import yaml

from helm import of_kind, render

CHART = "gateway"
NAMESPACE = "carbon-portal"
UI_HOSTS = ["teacher.localhost", "student.localhost", "admin.localhost"]
ADMIN_HOST = "admin.localhost"  # decision 043

# The whole public API, (outside path, pathType, Service). A new public route is added here
# on purpose, in the same PR as the gateway change.
PUBLIC_ROUTES = {
    ("/api/auth/login", "Exact", "auth-service"),
    ("/api/auth/refresh", "Exact", "auth-service"),
    ("/api/auth/logout", "Exact", "auth-service"),
    ("/api/auth/me", "Exact", "auth-service"),
    ("/api/people/students", "Prefix", "people-service"),
    ("/api/people/teachers", "Prefix", "people-service"),
    ("/api/schedule/classes", "Prefix", "schedule-service"),
    ("/api/schedule/rooms", "Prefix", "schedule-service"),
    ("/api/schedule/holidays", "Prefix", "schedule-service"),  # decision 052
    ("/api/curriculum/programmes", "Prefix", "curriculum-service"),
    ("/api/curriculum/subjects", "Prefix", "curriculum-service"),
    ("/api/curriculum/semesters", "Prefix", "curriculum-service"),
    ("/api/curriculum/courses", "Prefix", "curriculum-service"),
    ("/api/curriculum/programme-enrolments", "Prefix", "curriculum-service"),
    ("/api/curriculum/course-enrolments", "Prefix", "curriculum-service"),
    ("/api/curriculum/students", "Prefix", "curriculum-service"),  # overview, decision 035
    ("/api/attendance/sessions", "Prefix", "attendance-service"),  # decision 038
    ("/api/attendance/check-ins", "Prefix", "attendance-service"),
    ("/api/anomaly/warnings", "Exact", "anomaly-service"),  # decision 042
    ("/api/anomaly/runs", "Exact", "anomaly-service"),
}
# Admin-only routes (decision 043): on ADMIN_HOST and no other host.
ADMIN_ROUTES = {("/api/auth/users", "Prefix", "auth-service")}  # list, create, change, delete (046)
# Routes every service has that must never be reachable from outside.
INTERNAL_PATHS = [
    "/health",
    "/ready",
    "/metrics",
    "/docs",
    "/openapi.json",
    "/.well-known/jwks.json",
]
API_MIDDLEWARES = ["gateway-body-limit", "gateway-api-headers", "gateway-strip-prefix"]


@pytest.fixture(scope="module")
def objects() -> list[dict]:
    return render(CHART, "--namespace", NAMESPACE)


def middleware(objects, name: str) -> dict:
    (item,) = [m for m in of_kind(objects, "Middleware") if m["metadata"]["name"] == name]
    return item["spec"]


def ingress(objects, name: str) -> dict:
    (item,) = [i for i in of_kind(objects, "Ingress") if i["metadata"]["name"] == name]
    return item


def chain(item: dict) -> str:
    """The middlewares annotation of an Ingress."""
    return item["metadata"]["annotations"]["traefik.ingress.kubernetes.io/router.middlewares"]


def routes(objects) -> list[tuple[str, str, str, str]]:
    """(host, path, pathType, Service) of every Ingress path in the chart."""
    return [
        (rule["host"], path["path"], path["pathType"], path["backend"]["service"]["name"])
        for item in of_kind(objects, "Ingress")
        for rule in item["spec"]["rules"]
        for path in rule["http"]["paths"]
    ]


def routed(objects, url_path: str) -> bool:
    """Would Traefik send this outside path to a service? Kubernetes Ingress matching rules."""
    for _, path, path_type, _ in routes(objects):
        if path_type == "Exact" and url_path == path:
            return True
        if path_type == "Prefix" and (url_path == path or url_path.startswith(path + "/")):
            return True
    return False


def strip(objects, url_path: str) -> str:
    """The path the service sees after the strip-prefix middleware."""
    for prefix in middleware(objects, "gateway-strip-prefix")["stripPrefix"]["prefixes"]:
        if url_path.startswith(prefix + "/"):
            return url_path[len(prefix) :]
    raise AssertionError(f"{url_path} is not stripped")


def test_only_the_listed_routes_are_public_on_every_ui_host(objects):
    expected = {(host, *route) for host in UI_HOSTS for route in PUBLIC_ROUTES}
    expected |= {(ADMIN_HOST, *route) for route in ADMIN_ROUTES}
    found = routes(objects)
    assert len(found) == len(set(found))  # no route twice
    assert set(found) == expected


@pytest.mark.parametrize(
    "name", ["auth", "people", "schedule", "curriculum", "attendance", "anomaly"]
)
@pytest.mark.parametrize("internal", INTERNAL_PATHS)
def test_internal_routes_of_the_services_are_not_reachable(objects, name, internal):
    """/metrics, /docs, the JWKS ... stay inside the cluster (decision 025, allow-list)."""
    assert not routed(objects, f"/api/{name}{internal}")
    assert not routed(objects, internal)


def test_prefix_routes_do_not_match_longer_names(objects):
    """`/api/people/students` must not open `/api/people/studentsX` or anything else."""
    assert routed(objects, "/api/people/students/0b4c")
    assert not routed(objects, "/api/people/studentsX")
    assert not routed(objects, "/api/auth/login/x")  # Exact means exact
    # Decision 042: the history routes of attendance-service stay inside the cluster.
    assert not routed(objects, "/api/attendance/records")
    assert not routed(objects, "/api/attendance/history")


def test_user_admin_route_is_on_the_admin_host_only(objects):
    """Decisions 043, 046: list, create, change and delete users on admin.localhost only."""
    users = [r for r in routes(objects) if r[1] == "/api/auth/users"]
    assert users == [(ADMIN_HOST, "/api/auth/users", "Prefix", "auth-service")]
    assert routed(objects, "/api/auth/users/0b4c")  # change and delete one login
    assert not routed(objects, "/api/auth/usersX")
    assert strip(objects, "/api/auth/users") == "/users"
    admin = ingress(objects, "gateway-admin")
    assert [rule["host"] for rule in admin["spec"]["rules"]] == [ADMIN_HOST]


def test_services_see_their_own_paths_without_the_api_prefix(objects):
    """Decision 017: services know no prefix; /api/<name> is cut off by the gateway."""
    assert strip(objects, "/api/auth/login") == "/login"
    assert strip(objects, "/api/people/students/0b4c") == "/students/0b4c"
    assert strip(objects, "/api/schedule/rooms") == "/rooms"
    for _, path, _, _ in routes(objects):
        assert strip(objects, path).count("/api") == 0


@pytest.mark.parametrize("service", sorted({route[2] for route in PUBLIC_ROUTES}))
def test_every_backend_is_a_service_and_port_of_its_own_chart(service):
    """The gateway points at Services of other charts by name: they must exist there."""
    (item,) = of_kind(render(service), "Service")
    assert item["metadata"]["name"] == service
    assert "http" in {p["name"] for p in item["spec"]["ports"]}


def test_api_routes_are_https_only_with_their_middlewares(objects):
    for item in of_kind(objects, "Ingress"):
        notes = item["metadata"]["annotations"]
        assert notes["traefik.ingress.kubernetes.io/router.entrypoints"] == "websecure"
        assert notes["traefik.ingress.kubernetes.io/router.tls"] == "true"
        refs = chain(item).split(",")
        names = [ref.removeprefix(f"{NAMESPACE}-").removesuffix("@kubernetescrd") for ref in refs]
        assert names[-3:] == API_MIDDLEWARES  # the strip comes last, after the checks
        defined = {m["metadata"]["name"] for m in of_kind(objects, "Middleware")}
        assert set(names) <= defined


def test_only_login_is_rate_limited(objects):
    login = ingress(objects, "gateway-login")
    assert {path for _, path, _, _ in routes([login])} == {"/api/auth/login"}
    assert chain(login).startswith(f"{NAMESPACE}-gateway-login-limit@kubernetescrd,")
    assert "login-limit" not in chain(ingress(objects, "gateway-api"))

    limit = middleware(objects, "gateway-login-limit")["rateLimit"]
    # one bucket per host: k3d hides the client IP behind 4 node IPs (decision 025)
    assert limit == {
        "average": 10,
        "period": "1m",
        "burst": 5,
        "sourceCriterion": {"requestHost": True},
    }


def test_api_answers_are_not_cached_and_bodies_are_small(objects):
    headers = middleware(objects, "gateway-api-headers")["headers"]
    assert headers["customResponseHeaders"]["Cache-Control"] == "no-store"
    assert headers["contentTypeNosniff"] is True
    assert middleware(objects, "gateway-body-limit")["buffering"]["maxRequestBodyBytes"] <= 65536


def test_plain_http_on_every_ui_host_is_redirected_to_https(objects):
    (route,) = of_kind(objects, "IngressRoute")
    assert route["spec"]["entryPoints"] == ["web"]
    (rule,) = route["spec"]["routes"]
    assert rule["match"] == " || ".join(f"Host(`{host}`)" for host in UI_HOSTS)
    assert [m["name"] for m in rule["middlewares"]] == ["gateway-https-redirect"]
    assert rule["services"] == [{"name": "noop@internal", "kind": "TraefikService"}]

    redirect = middleware(objects, "gateway-https-redirect")["redirectScheme"]
    assert redirect == {"scheme": "https", "port": "8443", "permanent": True}


def test_phone_hosts_get_the_same_routes_and_the_redirect():
    """Decision 040: `make phone` adds host names; they carry exactly the public routes."""
    extra = ["teacher.192-168-1-23.sslip.io", "student.192-168-1-23.sslip.io"]
    objects = render(
        CHART, "--namespace", NAMESPACE, "--set", "extraHosts={" + ",".join(extra) + "}"
    )
    expected = {(host, *route) for host in UI_HOSTS + extra for route in PUBLIC_ROUTES}
    expected |= {(ADMIN_HOST, *route) for route in ADMIN_ROUTES}  # never on a phone host
    assert set(routes(objects)) == expected
    (redirect,) = of_kind(objects, "IngressRoute")
    match = redirect["spec"]["routes"][0]["match"]
    assert all(f"Host(`{host}`)" in match for host in UI_HOSTS + extra)


def test_certificate_names_match_the_ui_hosts():
    """Decision 054: the mkcert certificate covers every UI host, in the Secret Traefik reads."""
    root = Path(__file__).parents[2]
    makefile = (root / "Makefile").read_text(encoding="utf-8")
    values = yaml.safe_load(
        (root / "deploy" / "helm" / CHART / "values.yaml").read_text(encoding="utf-8")
    )
    hosts = re.search(r"^CERT_HOSTS := (.+)$", makefile, re.MULTILINE)
    secret = re.search(r"^CERT_SECRET := (.+)$", makefile, re.MULTILINE)
    assert hosts and hosts[1].split() == values["hosts"] == UI_HOSTS
    assert secret and secret[1].strip() == values["tlsSecret"]


def test_without_a_certificate_traefik_keeps_its_own(objects):
    """Decision 054: a TLSStore that names a missing Secret must never be installed."""
    assert of_kind(objects, "TLSStore") == []
