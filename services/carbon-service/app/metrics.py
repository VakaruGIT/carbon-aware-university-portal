"""Prometheus metrics. Names and labels: README -> Metrics."""

from collections.abc import Callable, Iterator
from enum import StrEnum

from prometheus_client import Counter
from prometheus_client.core import GaugeMetricFamily
from prometheus_client.registry import Collector

# Counted in energy_fetch.py on every API call. status: ok | rate_limited | error
ENERGY_CHARTS_REQUESTS = Counter(
    "energy_charts_requests_total",
    "Calls to the Energy-Charts API",
    ["endpoint", "status"],
)


class Source(StrEnum):
    """Where a region's values come from (GET /regions `source`)."""

    LIVE = "live"  # the last call worked
    CACHE = "cache"  # last good value after a failure
    OVERRIDE = "override"  # forced for the demo


class RegionCollector(Collector):
    """Reads the current snapshot at every scrape, so metrics always match GET /regions."""

    def __init__(self, snapshot: Callable[[], dict]) -> None:
        self._snapshot = snapshot

    def collect(self) -> Iterator[GaugeMetricFamily]:
        gauges = {
            "carbon_gco2_kwh": GaugeMetricFamily(
                "region_carbon_gco2_kwh", "Carbon intensity", labels=["region"]
            ),
            "price_eur_mwh": GaugeMetricFamily(
                "region_price_eur_mwh", "Electricity price", labels=["region"]
            ),
            "score": GaugeMetricFamily(
                "region_score", "Region score, 0 = best, 1 = worst", labels=["region"]
            ),
            "data_age_seconds": GaugeMetricFamily(
                "region_data_age_seconds", "Age of the value in use", labels=["region"]
            ),
        }
        source = GaugeMetricFamily(
            "region_data_source", "1 for the active data source", labels=["region", "source"]
        )

        for row in self._snapshot()["regions"]:
            region = row["region"]
            for key, gauge in gauges.items():
                if row[key] is not None:
                    gauge.add_metric([region], row[key])
            for name in Source:
                source.add_metric([region, name.value], 1 if row["source"] == name else 0)

        yield from gauges.values()
        yield source
