"""Talk to the Energy-Charts API. Decision 005.

Only downloads data. The math is in carbon.py and scoring.py; caching is in store.py.
"""

import time

import httpx

from app.metrics import ENERGY_CHARTS_REQUESTS


class EnergyChartsError(Exception):
    """The API call failed (network error, timeout, bad status)."""


class RateLimitedError(EnergyChartsError):
    """HTTP 429: too many requests. `retry_after` = seconds to wait (or None)."""

    def __init__(self, retry_after: float | None) -> None:
        super().__init__(f"rate limited, retry after {retry_after} s")
        self.retry_after = retry_after


class EnergyChartsClient:
    def __init__(
        self,
        base_url: str = "https://api.energy-charts.info",
        timeout: float = 20,
        client: httpx.Client | None = None,
    ) -> None:
        self._client = client or httpx.Client(base_url=base_url, timeout=timeout)

    def public_power(self, country: str) -> dict:
        """Generation mix, e.g. country="fr"."""
        return self._get("/public_power", {"country": country})

    def price(self, zone: str) -> dict:
        """Day-ahead price, e.g. zone="DE-LU"."""
        return self._get("/price", {"bzn": zone})

    def _get(self, path: str, params: dict[str, str]) -> dict:
        def count(status: str) -> None:
            ENERGY_CHARTS_REQUESTS.labels(endpoint=path, status=status).inc()

        try:
            response = self._client.get(path, params=params)
        except httpx.HTTPError as exc:
            count("error")
            raise EnergyChartsError(f"{path} {params}: {exc}") from exc

        if response.status_code == 429:
            count("rate_limited")
            retry_after = response.headers.get("Retry-After")
            raise RateLimitedError(float(retry_after) if retry_after else None)
        if response.status_code != 200:
            count("error")
            raise EnergyChartsError(f"{path} {params}: HTTP {response.status_code}")
        count("ok")
        return response.json()


def current_price(price_json: dict, now: float | None = None) -> tuple[int, float] | None:
    """Return (unix_seconds, EUR/MWh) of the latest slot that is not in the future.

    The API also returns tomorrow's prices; those are skipped.
    """
    now = time.time() if now is None else now
    slots = zip(price_json.get("unix_seconds") or [], price_json.get("price") or [], strict=False)
    past = [(t, p) for t, p in slots if t <= now and p is not None]
    return max(past) if past else None
