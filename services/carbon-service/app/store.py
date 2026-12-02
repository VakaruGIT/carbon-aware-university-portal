"""The service's memory: latest values per region, cache fallback, demo override.

refresh() asks Energy-Charts for one region. If that fails, the old value stays and is
reported as `source: cache`. snapshot() builds the answer for GET /regions.
"""

import math
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from app.carbon import carbon_intensity
from app.energy_fetch import (
    EnergyChartsClient,
    EnergyChartsError,
    RateLimitedError,
    current_price,
)
from app.metrics import Source
from app.scoring import best_region, score_regions

ATTRIBUTION = (
    "Data: Energy-Charts.info (Fraunhofer ISE), prices: Bundesnetzagentur | SMARD.de, CC BY 4.0"
)
DEFAULT_RATE_LIMIT_WAIT = 60.0


class RefreshStatus(StrEnum):
    """Answer of request_refresh (decision 056)."""

    STARTED = "started"  # a new round starts now
    RUNNING = "running"  # a round is already running; no second one on top
    PAUSED = "paused"  # Energy-Charts answered 429; no calls until the wait is over


@dataclass(frozen=True)
class Region:
    country: str  # Energy-Charts /public_power?country=
    zone: str  # Energy-Charts /price?bzn=


@dataclass
class _Reading:
    carbon: float | None = None
    price: float | None = None
    fetched_at: float | None = None  # time of the last successful refresh
    last_ok: bool = False  # did the last refresh succeed?


class Store:
    def __init__(
        self,
        regions: dict[str, Region],
        client: EnergyChartsClient,
        carbon_weight: float = 0.7,
        price_weight: float = 0.3,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._regions = regions
        self._client = client
        self._carbon_weight = carbon_weight
        self._price_weight = price_weight
        self._clock = clock
        self._readings = {name: _Reading() for name in regions}
        self._override: dict[str, dict[str, float]] = {}
        self._blocked_until = 0.0  # after HTTP 429, no calls until this time
        self._round_running = False
        self._wake = threading.Event()  # set by request_refresh: start a round now
        self._lock = threading.Lock()

    def refresh(self, name: str) -> bool:
        """Fetch fresh carbon and price for one region. Returns True on success."""
        region = self._regions[name]
        now = self._clock()
        carbon = price = None
        if now >= self._blocked_until:
            try:
                carbon = carbon_intensity(self._client.public_power(region.country))
                price = current_price(self._client.price(region.zone), now)
            except RateLimitedError as exc:
                self._blocked_until = now + (exc.retry_after or DEFAULT_RATE_LIMIT_WAIT)
            except EnergyChartsError:
                pass
        ok = carbon is not None and price is not None

        with self._lock:
            reading = self._readings[name]
            reading.last_ok = ok
            if ok:
                reading.carbon, reading.price, reading.fetched_at = carbon[1], price[1], now
        return ok

    def set_override(self, values: dict[str, dict[str, float]]) -> None:
        """Force carbon/price for some regions (demo). Unknown region -> ValueError."""
        unknown = set(values) - set(self._regions)
        if unknown:
            raise ValueError(f"unknown regions: {sorted(unknown)}")
        with self._lock:
            self._override = dict(values)

    def clear_override(self) -> None:
        with self._lock:
            self._override = {}

    def snapshot(self) -> dict:
        """Everything GET /regions returns."""
        now = self._clock()
        rows = {}
        with self._lock:
            for name, reading in self._readings.items():
                if name in self._override:
                    forced = self._override[name]
                    rows[name] = (
                        forced["carbon_gco2_kwh"],
                        forced["price_eur_mwh"],
                        Source.OVERRIDE,
                        0,
                    )
                elif reading.fetched_at is None:
                    rows[name] = (None, None, None, None)
                else:
                    source = Source.LIVE if reading.last_ok else Source.CACHE
                    age = now - reading.fetched_at
                    rows[name] = (reading.carbon, reading.price, source, age)

        scores = score_regions(
            {n: r[0] for n, r in rows.items()},
            {n: r[1] for n, r in rows.items()},
            self._carbon_weight,
            self._price_weight,
        )
        return {
            "best_region": best_region(scores),
            "regions": [
                {
                    "region": name,
                    "carbon_gco2_kwh": carbon,
                    "price_eur_mwh": price,
                    "score": scores[name],
                    "source": source,
                    "data_age_seconds": age,
                }
                for name, (carbon, price, source, age) in rows.items()
            ],
            "attribution": ATTRIBUTION,
        }

    def request_refresh(self) -> tuple[RefreshStatus, int]:
        """Ask the poller to start a round now (decision 056). No cooldown.

        Returns the status and, for PAUSED, the seconds left of the API's Retry-After.
        """
        now = self._clock()
        with self._lock:
            if self._blocked_until > now:
                return RefreshStatus.PAUSED, math.ceil(self._blocked_until - now)
            if self._round_running or self._wake.is_set():
                return RefreshStatus.RUNNING, 0
            self._wake.set()
        return RefreshStatus.STARTED, 0

    def poll_forever(self, interval: float, stagger: float, stop: threading.Event) -> None:
        """Refresh all regions every `interval` s, `stagger` s apart (API rate limit).

        request_refresh() ends the wait between two rounds early.
        """
        while not stop.is_set():
            started = self._clock()
            with self._lock:
                self._wake.clear()
                self._round_running = True
            try:
                for name in self._regions:
                    self.refresh(name)
                    if stop.wait(stagger):
                        return
            finally:
                with self._lock:
                    self._round_running = False
            self._wait_for_next_round(started + interval, stop)

    def _wait_for_next_round(self, deadline: float, stop: threading.Event) -> None:
        """Sleep until `deadline`, a refresh request, or stop (checked every second)."""
        while not stop.is_set():
            left = deadline - self._clock()
            if left <= 0 or self._wake.wait(min(left, 1.0)):
                return
