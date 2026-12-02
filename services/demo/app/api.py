"""Showcase backend: collects data for the page and applies scenarios. Decision 016."""

import logging
import os
import time
from dataclasses import asdict

import httpx
from fastapi import APIRouter, HTTPException, Response

from app.showcase import (
    Region,
    Scenario,
    moves_from_prometheus,
    parse_map_points,
    scenario_override,
    tour_steps,
)
from app.topology import PLATFORM_HUB, build_links, build_services

CARBON_SERVICE_URL = os.getenv("CARBON_SERVICE_URL", "http://carbon-service:8000")
SCHEDULER_URL = os.getenv("SCHEDULER_URL", "http://region-scheduler:8000")
PROMETHEUS_URL = os.getenv(
    "PROMETHEUS_URL", "http://monitoring-kube-prometheus-prometheus.monitoring:9090"
)
MAP_POINTS = parse_map_points(os.getenv("MAP_POINTS"))
HISTORY_SECONDS = 6 * 3600
TIMEOUT = 3.0

log = logging.getLogger("demo.showcase")
router = APIRouter(prefix="/api")


def _get_json(url: str, params: dict | None = None) -> dict | None:
    """GET JSON, or None if the service is not reachable (that part of the page is hidden)."""
    try:
        response = httpx.get(url, params=params, timeout=TIMEOUT)
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("%s unavailable: %s", url, exc)
        return None


def _scheduler_decisions() -> dict:
    """deployment -> {region, target, reason}; empty if the scheduler is down."""
    status = _get_json(f"{SCHEDULER_URL}/status") or {}
    return status.get("decisions") or {}


def _demo_status() -> dict:
    return _scheduler_decisions().get("demo") or {}


def _history() -> list[dict] | None:
    end = time.time()
    data = _get_json(
        f"{PROMETHEUS_URL}/api/v1/query_range",
        {
            "query": 'scheduler_workload_region{deployment="demo"} == 1',
            "start": end - HISTORY_SECONDS,
            "end": end,
            "step": 30,
        },
    )
    if data is None or data.get("status") != "success":
        return None
    return moves_from_prometheus(data["data"]["result"])


@router.get("/showcase")
def showcase() -> dict:
    """Everything the page shows, in one answer."""
    regions = _get_json(f"{CARBON_SERVICE_URL}/regions")
    decisions = _scheduler_decisions()
    demo = decisions.get("demo") or {}
    history = _history()
    carbon_aware = {
        name: Region(d["region"]) if d.get("region") in Region else None
        for name, d in decisions.items()
    }
    services = build_services(carbon_aware, MAP_POINTS, monitoring=history is not None)

    rows = []
    for region, point in MAP_POINTS.items():
        live = next((r for r in (regions or {}).get("regions", []) if r["region"] == region), {})
        rows.append({"region": region, **point, **{k: v for k, v in live.items() if k != "region"}})

    return {
        "regions": rows,
        "best_region": (regions or {}).get("best_region"),
        "current_region": demo.get("region"),
        "last_reason": demo.get("reason"),
        "history": history,
        "platform_hub": PLATFORM_HUB,
        "services": [asdict(service) for service in services],
        "links": build_links(services),
        "served_by": {
            "pod": os.getenv("POD_NAME", "local"),
            "node": os.getenv("NODE_NAME", "local"),
        },
        "available": {
            "carbon_service": regions is not None,
            "scheduler": bool(demo),
            "history": history is not None,
        },
        "attribution": (regions or {}).get("attribution"),
    }


@router.get("/tour")
def tour() -> dict:
    """The steps of Enter demo, for the region demo runs in now (README -> Demo mode)."""
    current = _demo_status().get("region")
    return {"steps": tour_steps(Region(current) if current in Region else None)}


@router.post("/scenario/{scenario}")
def apply_scenario(scenario: Scenario) -> dict:
    """A showcase button: send a prepared override to carbon-service (or clear it)."""
    current = _demo_status().get("region")
    regions = _get_json(f"{CARBON_SERVICE_URL}/regions") or {}
    live_carbon = {
        Region(r["region"]): r.get("carbon_gco2_kwh")
        for r in regions.get("regions", [])
        if r.get("region") in Region
    }
    body = scenario_override(scenario, Region(current) if current in Region else None, live_carbon)

    try:
        if body is None:
            response = httpx.delete(f"{CARBON_SERVICE_URL}/override", timeout=TIMEOUT)
        else:
            response = httpx.post(f"{CARBON_SERVICE_URL}/override", json=body, timeout=TIMEOUT)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"carbon-service unavailable: {exc}") from exc
    log.info("scenario %s applied: %s", scenario, body)
    return {"scenario": scenario, "override": body}


@router.post("/refresh", status_code=202)
def refresh_data(response: Response) -> dict:
    """Fetch fresh data: start a poll round in carbon-service now (decision 056).

    202 {"refresh": "started" | "running"}; 429 + Retry-After only after an Energy-Charts 429;
    502 when carbon-service cannot be reached.
    """
    try:
        answer = httpx.post(f"{CARBON_SERVICE_URL}/refresh", timeout=TIMEOUT)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"carbon-service unavailable: {exc}") from exc
    if answer.status_code == 429:
        retry_after = answer.headers.get("Retry-After", "60")
        raise HTTPException(
            status_code=429,
            detail=f"Energy-Charts asks to wait {retry_after} s",
            headers={"Retry-After": retry_after},
        )
    if answer.status_code != 202:
        raise HTTPException(
            status_code=502, detail=f"carbon-service answered HTTP {answer.status_code}"
        )
    log.info("fresh data requested: %s", answer.text)
    return answer.json()
