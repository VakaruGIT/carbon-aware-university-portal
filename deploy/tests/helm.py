"""Helpers: render our own charts with `helm template` (offline) and load YAML."""

import subprocess
from pathlib import Path

import yaml

DEPLOY = Path(__file__).resolve().parent.parent
CHARTS_DIR = DEPLOY / "helm"
MONITORING_VALUES = DEPLOY / "monitoring" / "values.yaml"

SERVICE_MONITOR_API = "monitoring.coreos.com/v1/ServiceMonitor"
PROMETHEUS_RULE_API = "monitoring.coreos.com/v1/PrometheusRule"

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
