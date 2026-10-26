"""Helpers: render our own charts with `helm template` (offline) and load YAML."""

import subprocess
from pathlib import Path

import yaml

DEPLOY = Path(__file__).resolve().parent.parent
CHARTS_DIR = DEPLOY / "helm"
MONITORING_VALUES = DEPLOY / "monitoring" / "values.yaml"

SERVICE_MONITOR_API = "monitoring.coreos.com/v1/ServiceMonitor"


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
