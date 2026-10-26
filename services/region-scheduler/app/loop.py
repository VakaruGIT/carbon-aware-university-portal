"""One scheduler round: ask carbon-service -> decide per Deployment -> move. Plus metrics."""

import logging
import threading
import time
from collections.abc import Callable

import httpx
from prometheus_client import Counter, Gauge

from app.cluster import Cluster
from app.decide import Decision, Region, decide

log = logging.getLogger("region-scheduler")

WORKLOAD_REGION = Gauge(
    "scheduler_workload_region", "1 for the region each workload is in", ["deployment", "region"]
)
MOVES = Counter("scheduler_moves_total", "Moves done", ["deployment", "from", "to"])
LAST_MOVE = Gauge("scheduler_last_move_timestamp_seconds", "Time of the last move", ["deployment"])
CARBON_UP = Gauge("scheduler_carbon_service_up", "1 if the last /regions call worked")
LAST_RUN = Gauge("scheduler_last_run_timestamp_seconds", "Time of the last loop")


def parse_regions(data: dict) -> tuple[Region | None, dict[Region, float | None]]:
    """carbon-service /regions answer -> (best region, score per region). Unknown names skipped."""
    best = data.get("best_region")
    best_region = Region(best) if best in Region else None
    scores = {
        Region(r["region"]): r.get("score")
        for r in data.get("regions", [])
        if r.get("region") in Region
    }
    return best_region, scores


def http_fetcher(base_url: str, timeout: float = 10) -> Callable[[], dict]:
    def fetch() -> dict:
        response = httpx.get(f"{base_url}/regions", timeout=timeout)
        response.raise_for_status()
        return response.json()

    return fetch


class Scheduler:
    def __init__(
        self,
        cluster: Cluster,
        fetch_regions: Callable[[], dict],
        min_gap: float = 0.15,
        min_stay: float = 600,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._cluster = cluster
        self._fetch = fetch_regions
        self._min_gap = min_gap
        self._min_stay = min_stay
        self._clock = clock
        self.last_decisions: dict[str, Decision] = {}  # for GET /status
        self.last_regions: dict[str, Region | None] = {}  # region after the last round

    def run_once(self) -> dict[str, Decision]:
        now = self._clock()
        LAST_RUN.set(now)
        try:
            best, scores = parse_regions(self._fetch())
        except Exception as exc:  # carbon-service down or bad answer -> no blind moves (N8)
            CARBON_UP.set(0)
            log.warning("carbon-service unavailable, no moves: %s", exc)
            return {}
        CARBON_UP.set(1)

        decisions: dict[str, Decision] = {}
        regions: dict[str, Region | None] = {}
        for workload in self._cluster.carbon_aware():
            decision = decide(
                workload.region,
                best,
                scores,
                workload.last_move,
                now,
                self._min_gap,
                self._min_stay,
            )
            region = workload.region
            if decision.target is not None:
                try:
                    self._cluster.move(workload.name, decision.target, workload.region, now)
                except Exception as exc:  # one failed patch must not stop the others
                    decision = Decision(None, f"move to {decision.target} failed: {exc}")
                else:
                    MOVES.labels(
                        workload.name, str(workload.region or "none"), decision.target
                    ).inc()
                    LAST_MOVE.labels(workload.name).set(now)
                    region = decision.target
            log.info("%s: %s", workload.name, decision.reason)
            for r in Region:
                WORKLOAD_REGION.labels(workload.name, r).set(1 if r == region else 0)
            decisions[workload.name] = decision
            regions[workload.name] = region

        self.last_decisions = decisions
        self.last_regions = regions
        return decisions

    def run_forever(self, interval: float, stop: threading.Event) -> None:
        while not stop.is_set():
            try:
                self.run_once()
            except Exception:  # e.g. Kubernetes API down: log and try again next round
                log.exception("scheduler round failed")
            stop.wait(interval)
