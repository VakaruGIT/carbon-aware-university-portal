"""carbon-service HTTP API. Docs: services/carbon-service/README.md."""

import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path

import yaml
from fastapi import FastAPI, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, REGISTRY, generate_latest
from pydantic import BaseModel

from app import tracing
from app.energy_fetch import EnergyChartsClient
from app.metrics import RegionCollector
from app.store import RefreshStatus, Region, Store

# --- configuration (environment variables, defaults in README) ---
ENERGY_CHARTS_URL = os.getenv("ENERGY_CHARTS_URL", "https://api.energy-charts.info")
POLL_INTERVAL_SECONDS = float(os.getenv("POLL_INTERVAL_SECONDS", "900"))
POLL_STAGGER_SECONDS = float(os.getenv("POLL_STAGGER_SECONDS", "40"))
CARBON_WEIGHT = float(os.getenv("CARBON_WEIGHT", "0.7"))
PRICE_WEIGHT = float(os.getenv("PRICE_WEIGHT", "0.3"))
HTTP_TIMEOUT_SECONDS = float(os.getenv("HTTP_TIMEOUT_SECONDS", "20"))
REGIONS_FILE = os.getenv("REGIONS_FILE", str(Path(__file__).parent.parent / "regions.yaml"))


def load_regions(path: str) -> dict[str, Region]:
    with open(path, encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    return {name: Region(country=v["country"], zone=v["zone"]) for name, v in raw.items()}


store = Store(
    load_regions(REGIONS_FILE),
    EnergyChartsClient(ENERGY_CHARTS_URL, HTTP_TIMEOUT_SECONDS),
    CARBON_WEIGHT,
    PRICE_WEIGHT,
)
REGISTRY.register(RegionCollector(store.snapshot))


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start the background poller with the app, stop it on shutdown."""
    stop = threading.Event()
    poller = threading.Thread(
        target=store.poll_forever,
        args=(POLL_INTERVAL_SECONDS, POLL_STAGGER_SECONDS, stop),
        daemon=True,
    )
    poller.start()
    yield
    stop.set()


app = FastAPI(title="carbon-service", lifespan=lifespan)
tracing.setup(app, "carbon-service")  # decision 049


class RegionValues(BaseModel):
    carbon_gco2_kwh: float
    price_eur_mwh: float


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness/readiness check for Kubernetes probes."""
    return {"status": "ok"}


@app.get("/metrics")
def metrics() -> Response:
    """Prometheus scrape endpoint."""
    return Response(generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST)


@app.get("/regions")
def regions() -> dict:
    """Carbon, price, score, source and data age per region, plus the best region."""
    return store.snapshot()


@app.post("/override")
def set_override(values: dict[str, RegionValues]) -> dict:
    """Demo: force carbon/price for some regions until DELETE /override."""
    try:
        store.set_override({name: v.model_dump() for name, v in values.items()})
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return store.snapshot()


@app.post("/refresh", status_code=202)
def refresh() -> dict[str, str]:
    """Start a poll round now (decision 056); 429 + Retry-After only after an API 429."""
    status, wait = store.request_refresh()
    if status is RefreshStatus.PAUSED:
        raise HTTPException(
            status_code=429,
            detail=f"Energy-Charts asks to wait {wait} s",
            headers={"Retry-After": str(wait)},
        )
    return {"refresh": status}


@app.delete("/override")
def clear_override() -> dict:
    """Back to live data."""
    store.clear_override()
    return store.snapshot()
