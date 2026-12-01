import pytest
import yaml

from helm import MONITORING_VALUES, secret_like_keys

PLATFORM = {"role": "platform"}


@pytest.fixture(scope="module")
def values() -> dict:
    return yaml.safe_load(MONITORING_VALUES.read_text(encoding="utf-8"))


def test_everything_runs_on_the_platform_node(values):
    """Decision 007: monitoring never moves with the regions."""
    prometheus = values["prometheus"]["prometheusSpec"]
    operator = values["prometheusOperator"]
    assert prometheus["nodeSelector"] == PLATFORM
    assert operator["nodeSelector"] == PLATFORM
    assert operator["admissionWebhooks"]["patch"]["nodeSelector"] == PLATFORM
    assert values["grafana"]["nodeSelector"] == PLATFORM
    assert values["kube-state-metrics"]["nodeSelector"] == PLATFORM


def test_node_region_label_is_exported(values):
    """Decision 008 maps a pod's node to its region with kube_node_labels{label_region}."""
    allowlist = values["kube-state-metrics"]["metricLabelsAllowlist"]
    assert "nodes=[region,role]" in allowlist


def test_prometheus_selects_service_monitors_of_all_namespaces(values):
    """Our services live in carbon-portal, the stack in monitoring."""
    spec = values["prometheus"]["prometheusSpec"]
    for key in (
        "serviceMonitorSelectorNilUsesHelmValues",
        "podMonitorSelectorNilUsesHelmValues",
        "ruleSelectorNilUsesHelmValues",
        "probeSelectorNilUsesHelmValues",
    ):
        assert spec[key] is False


def test_prometheus_data_is_persistent_and_capped(values):
    """Decision 014: 5Gi volume, retention size below it."""
    spec = values["prometheus"]["prometheusSpec"]
    claim = spec["storageSpec"]["volumeClaimTemplate"]["spec"]
    assert claim["resources"]["requests"]["storage"] == "5Gi"
    assert spec["retentionSize"] == "4GB"


def test_grafana_password_only_from_a_secret(values):
    """CLAUDE.md rule 8: no secret in the repo."""
    assert values["grafana"]["admin"]["existingSecret"] == "grafana-admin"
    assert list(secret_like_keys(values)) == []


def test_unused_parts_stay_off(values):
    """Decision 014: each costs RAM and the energy formula does not use them."""
    assert values["alertmanager"]["enabled"] is False
    assert values["nodeExporter"]["enabled"] is False


def test_grafana_has_tempo_as_a_data_source(values):
    """Decision 049: traces open in the same Grafana as the dashboards."""
    (tempo,) = [d for d in values["grafana"]["additionalDataSources"] if d["type"] == "tempo"]
    assert tempo["url"] == "http://tempo.monitoring:3200"


def test_tempo_runs_on_the_platform_node_and_takes_otlp_http():
    values = yaml.safe_load((MONITORING_VALUES.parent / "tempo-values.yaml").read_text())
    assert values["nodeSelector"] == PLATFORM
    assert values["tempo"]["receivers"]["otlp"]["protocols"]["http"]["endpoint"] == "0.0.0.0:4318"
    assert values["tempo"]["reportingEnabled"] is False
