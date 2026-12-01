"""Helpers: render our own charts with `helm template` (offline) and load YAML."""

import subprocess
from pathlib import Path

import yaml

DEPLOY = Path(__file__).resolve().parent.parent
CHARTS_DIR = DEPLOY / "helm"
MONITORING_VALUES = DEPLOY / "monitoring" / "values.yaml"

SERVICE_MONITOR_API = "monitoring.coreos.com/v1/ServiceMonitor"
PROMETHEUS_RULE_API = "monitoring.coreos.com/v1/PrometheusRule"

POSTGRES_VALUES = CHARTS_DIR / "postgres" / "values.yaml"
MAKEFILE = DEPLOY.parent / "Makefile"

DASHBOARD_CHART = "carbon-dashboard"
DASHBOARD_JSON = CHARTS_DIR / DASHBOARD_CHART / "files" / "carbon-portal.json"
DECISION_008 = DEPLOY.parent / "docs" / "decisions" / "008-energy-estimation-not-kepler.md"

# Metrics our rules and panels may read. Anything else in a query is a typo or a missing rule.
SOURCE_METRICS = {
    "region_carbon_gco2_kwh",
    "region_price_eur_mwh",
    "region_score",
    "region_data_age_seconds",
    "region_data_source",
    "kube_pod_info",
    "kube_node_labels",
    "container_cpu_usage_seconds_total",
    "container_memory_working_set_bytes",
    # anomaly-service, the AI row (decision 042); test_dashboard checks they exist in its code
    "anomaly_scans_total",
    "anomaly_last_scan_timestamp_seconds",
    "anomaly_rows_scored",
    "anomaly_warnings",
    "anomaly_reasons_total",
    "anomaly_scan_carbon_gco2_kwh",
    "anomaly_scan_energy_kwh",  # CodeCarbon (decision 047)
    "anomaly_scan_emissions_grams",
    # region-scheduler, the moves panels (spec F8); test_dashboard checks they exist in its code
    "scheduler_moves_total",
}


def chart_names() -> list[str]:
    return sorted(p.name for p in CHARTS_DIR.iterdir() if (p / "Chart.yaml").exists())


def render(chart: str, *extra_args: str) -> list[dict]:
    """Objects of a chart as `helm template` renders them, without a cluster."""
    out = subprocess.run(
        ["helm", "template", "test", str(CHARTS_DIR / chart), *extra_args],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return [doc for doc in yaml.safe_load_all(out) if doc]


def of_kind(objects: list[dict], kind: str) -> list[dict]:
    return [o for o in objects if o["kind"] == kind]


def recording_rules() -> list[dict]:
    """The rules of the carbon-dashboard chart, as rendered where the Operator CRDs exist."""
    rules = of_kind(
        render(DASHBOARD_CHART, "--api-versions", PROMETHEUS_RULE_API), "PrometheusRule"
    )
    (rule,) = rules
    (group,) = rule["spec"]["groups"]
    return group["rules"]


def secret_like_keys(node, path=""):
    """Paths of keys that would hold a literal password or token."""
    if isinstance(node, dict):
        for key, value in node.items():
            here = f"{path}.{key}" if path else key
            name = key.lower()
            # passwordKey / existingSecret only name a key inside a Secret, not a value
            if ("password" in name and name != "passwordkey") or name in ("token", "apikey"):
                yield here
            yield from secret_like_keys(value, here)
    elif isinstance(node, list):
        for item in node:
            yield from secret_like_keys(item, path)


WORKLOAD_KINDS = ("Deployment", "StatefulSet", "Job")


def workloads(objects: list[dict]) -> list[dict]:
    """Everything that runs pods: Deployments, StatefulSets and (hook) Jobs."""
    return [o for o in objects if o["kind"] in WORKLOAD_KINDS]


def pod_spec(workload: dict) -> dict:
    return workload["spec"]["template"]["spec"]


def secret_refs(workload: dict) -> set[str]:
    """Names of all Secrets a workload reads through secretKeyRef."""
    refs = set()
    for container in pod_spec(workload)["containers"]:
        for env in container.get("env", []):
            ref = env.get("valueFrom", {}).get("secretKeyRef")
            if ref:
                refs.add(ref["name"])
    return refs
