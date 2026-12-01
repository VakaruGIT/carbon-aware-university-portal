"""Calls to other services (decision 042): the admin login, attendance-service GET /records,
carbon-service GET /regions and region-scheduler GET /status (decision 047). Only reads; never
another service's database (rule 2)."""

import logging
import threading
from datetime import datetime
from enum import StrEnum

import httpx

from app import config
from app.features import Record

log = logging.getLogger("anomaly-service")

PAGE = 200  # the largest page attendance-service accepts (decision 017)

# Tests put an httpx.MockTransport here; in the cluster it stays None (real network).
TRANSPORT: httpx.BaseTransport | None = None


class Region(StrEnum):
    """Copy of the abstract regions (CLAUDE.md rule 7): never a country here."""

    WEST = "west"
    CENTRAL = "central"
    SOUTH = "south"


class ServiceError(Exception):
    """Another service did not answer as expected; the scan is retried on the next tick."""


def client() -> httpx.Client:
    return httpx.Client(timeout=config.service_timeout(), transport=TRANSPORT)


class AdminLogin:
    """The `auth-admin` login (decision 042). The access token is kept in memory and renewed
    after a 401 (it lives 15 minutes, a scan may take longer)."""

    def __init__(self) -> None:
        self.token: str | None = None
        self.lock = threading.Lock()

    def login(self) -> str:
        body = {"email": config.admin_email(), "password": config.admin_password()}
        with client() as http:
            response = http.post(f"{config.auth_service_url()}/login", json=body)
        if response.status_code != 200:
            raise ServiceError(f"admin login failed ({response.status_code})")
        self.token = response.json()["access_token"]
        return self.token

    def get(self, url: str, params: dict) -> dict:
        with self.lock:
            token = self.token or self.login()
        with client() as http:
            response = http.get(url, params=params, headers={"Authorization": f"Bearer {token}"})
            if response.status_code == 401:
                with self.lock:
                    token = self.login()
                response = http.get(
                    url, params=params, headers={"Authorization": f"Bearer {token}"}
                )
        if response.status_code != 200:
            raise ServiceError(f"GET {url} answered {response.status_code}")
        return response.json()


admin = AdminLogin()


def fetch_records(since: datetime, until: datetime) -> list[Record]:
    """Every attendance record of the sessions opened in [since, until), over all pages."""
    url = f"{config.attendance_service_url()}/records"
    records: list[Record] = []
    try:
        while True:
            params = {"from": since.isoformat(), "to": until.isoformat()}
            page = admin.get(url, {**params, "limit": PAGE, "offset": len(records)})
            records.extend(Record.parse(item) for item in page["items"])
            if not page["items"] or len(records) >= page["total"]:
                return records
    except (httpx.HTTPError, KeyError, ValueError, TypeError) as error:
        raise ServiceError(f"attendance records: {error.__class__.__name__}") from error


def own_region() -> tuple[Region | None, float | None]:
    """The region this service runs in, from region-scheduler GET /status, and that region's
    carbon intensity from carbon-service (decision 047). (None, None) when either does not
    answer; the caller then keeps the best region."""
    try:
        with client() as http:
            status = http.get(f"{config.region_scheduler_url()}/status")
            status.raise_for_status()
            mine = status.json().get("decisions", {}).get(config.deployment_name(), {})
            region = mine.get("region")
            if region not in Region:
                return None, None
            regions = http.get(f"{config.carbon_service_url()}/regions")
            regions.raise_for_status()
            carbon = next(
                (
                    r.get("carbon_gco2_kwh")
                    for r in regions.json().get("regions", [])
                    if r.get("region") == region
                ),
                None,
            )
        return Region(region), float(carbon) if carbon is not None else None
    except (httpx.HTTPError, ValueError, TypeError, AttributeError) as error:
        log.warning("own region not known: %s", error.__class__.__name__)
        return None, None


def best_region() -> tuple[Region | None, float | None]:
    """The best region and its carbon intensity, or (None, None) when carbon-service does not
    answer: the loop then waits for the deadline (decision 042)."""
    try:
        with client() as http:
            response = http.get(f"{config.carbon_service_url()}/regions")
        response.raise_for_status()
        data = response.json()
        best = data.get("best_region")
        if best not in Region:
            return None, None
        carbon = next(
            (r.get("carbon_gco2_kwh") for r in data.get("regions", []) if r.get("region") == best),
            None,
        )
        return Region(best), float(carbon) if carbon is not None else None
    except (httpx.HTTPError, ValueError, TypeError, AttributeError) as error:
        log.warning("carbon-service not available: %s", error.__class__.__name__)
        return None, None
