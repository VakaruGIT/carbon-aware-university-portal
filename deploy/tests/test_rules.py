import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from helm import (
    DASHBOARD_CHART,
    DECISION_008,
    PROMETHEUS_RULE_API,
    SOURCE_METRICS,
    of_kind,
    recording_rules,
    render,
)
from promql import metrics_in

# Same version as the cluster (kube-prometheus-stack 92.14.0 runs Prometheus v3.15.1).
PROMTOOL_IMAGE = "quay.io/prometheus/prometheus:v3.15.1"
RULES_TEST = Path(__file__).parent / "promtool" / "rules_test.yaml"


def test_no_rules_without_operator_crds():
    """The chart must still install where the monitoring stack does not exist yet."""
    assert of_kind(render(DASHBOARD_CHART), "PrometheusRule") == []


def test_one_group_of_five_rules():
    rendered = render(DASHBOARD_CHART, "--api-versions", PROMETHEUS_RULE_API)
    (rule,) = of_kind(rendered, "PrometheusRule")
    (group,) = rule["spec"]["groups"]
    assert len(group["rules"]) == 5


def test_rule_names_are_unique_and_follow_level_metric():
    names = [r["record"] for r in recording_rules()]
    assert len(names) == len(set(names))
    assert all(re.fullmatch(r"[a-z]+:[a-z0-9_]+(:[a-z]+)?", n) for n in names)


def test_coefficients_equal_decision_008():
    """The numbers in the rules are the ones written down in decision 008."""
    text = DECISION_008.read_text(encoding="utf-8")
    per_core = re.search(r"WATTS_PER_CORE\s*=\s*([\d.]+)", text).group(1)
    per_gb = re.search(r"WATTS_PER_GB\s*=\s*([\d.]+)", text).group(1)
    exprs = {r["record"]: r["expr"] for r in recording_rules()}
    assert f"* {per_core}" in exprs["pod:power_watts"]
    assert f"* {per_gb}" in exprs["pod:power_watts"]


def test_rules_read_only_known_metrics():
    """A typo in a metric name would silently produce no data."""
    rules = recording_rules()
    allowed = SOURCE_METRICS | {r["record"] for r in rules}
    for rule in rules:
        assert metrics_in(rule["expr"]) <= allowed, rule["record"]


def promtool_command(workdir: Path) -> list[str]:
    """promtool from PATH, else from the pinned Prometheus image through Docker."""
    if shutil.which("promtool"):
        return ["promtool"]
    if shutil.which("docker"):
        return [
            "docker",
            "run",
            "--rm",
            "-v",
            f"{workdir}:/work:ro",
            "-w",
            "/work",
            "--entrypoint",
            "promtool",
            PROMTOOL_IMAGE,
        ]
    pytest.fail(f"promtool not found: install it or Docker (image {PROMTOOL_IMAGE})")


def test_energy_math_with_promtool(tmp_path):
    """Fake CPU, memory, node-label and carbon series in -> watts and gCO2/h out."""
    (tmp_path / "rules.yaml").write_text(
        yaml.safe_dump({"groups": [{"name": "t", "rules": recording_rules()}]}), encoding="utf-8"
    )
    (tmp_path / "rules_test.yaml").write_text(
        RULES_TEST.read_text(encoding="utf-8"), encoding="utf-8"
    )
    # the container runs as another user and must be able to read the files
    os.chmod(tmp_path, 0o755)
    for f in tmp_path.iterdir():
        os.chmod(f, 0o644)

    command = promtool_command(tmp_path) + ["test", "rules", "rules_test.yaml"]
    result = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
