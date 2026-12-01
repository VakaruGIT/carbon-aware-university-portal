import json

from helm import (
    DASHBOARD_CHART,
    DASHBOARD_JSON,
    DEPLOY,
    SOURCE_METRICS,
    of_kind,
    recording_rules,
    render,
)
from promql import metrics_in

ATTRIBUTION = (
    "Data: Energy-Charts.info (Fraunhofer ISE), prices: Bundesnetzagentur | SMARD.de, CC BY 4.0"
)


def load() -> dict:
    return json.loads(DASHBOARD_JSON.read_text(encoding="utf-8"))


def test_dashboard_ids_and_uid_are_unique_and_fixed():
    dashboard = load()
    ids = [p["id"] for p in dashboard["panels"]]
    assert len(ids) == len(set(ids))
    assert dashboard["uid"] == "carbon-portal"  # links and the Makefile rely on it


def test_attribution_is_on_the_dashboard():
    """CLAUDE.md rule 9, plus the 'estimates' notice of decision 008."""
    texts = [p["options"]["content"] for p in load()["panels"] if p["type"] == "text"]
    assert any(ATTRIBUTION in t and "estimates" in t for t in texts)


def test_queries_use_only_defined_metrics():
    """Every metric in a panel is a rule of this chart or a known source metric."""
    allowed = SOURCE_METRICS | {r["record"] for r in recording_rules()}
    for panel in load()["panels"]:
        for target in panel.get("targets", []):
            assert metrics_in(target["expr"]) <= allowed, panel["title"]


def test_every_panel_uses_the_prometheus_datasource():
    for panel in load()["panels"]:
        for target in panel.get("targets", []):
            assert target["datasource"]["uid"] == "prometheus", panel["title"]


def test_config_map_carries_the_dashboard_for_the_grafana_sidecar():
    (config_map,) = of_kind(render(DASHBOARD_CHART), "ConfigMap")
    assert config_map["metadata"]["labels"]["grafana_dashboard"] == "1"
    assert json.loads(config_map["data"]["carbon-portal.json"]) == load()


def test_the_ai_row_reads_metrics_the_anomaly_service_really_exports():
    """A renamed metric in the service would leave the AI proof empty without any error."""
    code = (DEPLOY.parent / "services" / "anomaly-service" / "app" / "metrics.py").read_text()
    used = set()
    for panel in load()["panels"]:
        for target in panel.get("targets", []):
            used |= {m for m in metrics_in(target["expr"]) if m.startswith("anomaly_")}
    assert used, "the dashboard has no AI panels"
    for metric in used:
        assert f'"{metric}"' in code, metric


def test_the_moves_panels_read_metrics_the_region_scheduler_really_exports():
    """Spec F8: the dashboard shows moves. A renamed scheduler metric would empty the panels."""
    code = (DEPLOY.parent / "services" / "region-scheduler" / "app" / "loop.py").read_text()
    used = set()
    for panel in load()["panels"]:
        for target in panel.get("targets", []):
            used |= {m for m in metrics_in(target["expr"]) if m.startswith("scheduler_")}
    assert used, "the dashboard has no moves panel"
    for metric in used:
        assert f'"{metric}"' in code, metric
