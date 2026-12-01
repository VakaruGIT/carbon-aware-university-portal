"""region-scheduler HTTP API + background loop. Docs: services/region-scheduler/README.md."""

import logging
import os
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app import tracing
from app.cluster import Cluster
from app.loop import Scheduler, http_fetcher

# --- configuration (environment variables, defaults in README) ---
CARBON_SERVICE_URL = os.getenv("CARBON_SERVICE_URL", "http://carbon-service:8000")
LOOP_SECONDS = float(os.getenv("LOOP_SECONDS", "60"))
MIN_SCORE_GAP = float(os.getenv("MIN_SCORE_GAP", "0.15"))
MIN_STAY_SECONDS = float(os.getenv("MIN_STAY_SECONDS", "600"))
MAX_MOVES_PER_ROUND = int(os.getenv("MAX_MOVES_PER_ROUND", "2"))  # decision 045
NAMESPACE = os.getenv("NAMESPACE", "carbon-portal")  # chart sets it from the pod

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
scheduler: Scheduler | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Connect to Kubernetes, start the loop thread; stop it on shutdown."""
    global scheduler
    scheduler = Scheduler(
        Cluster(NAMESPACE),
        http_fetcher(CARBON_SERVICE_URL),
        min_gap=MIN_SCORE_GAP,
        min_stay=MIN_STAY_SECONDS,
        max_moves=MAX_MOVES_PER_ROUND,
    )
    stop = threading.Event()
    threading.Thread(target=scheduler.run_forever, args=(LOOP_SECONDS, stop), daemon=True).start()
    yield
    stop.set()


app = FastAPI(title="region-scheduler", lifespan=lifespan)
tracing.setup(app, "region-scheduler")  # decision 049


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness/readiness check for Kubernetes probes."""
    return {"status": "ok"}


@app.get("/metrics")
def metrics() -> Response:
    """Prometheus scrape endpoint."""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/status")
def status() -> dict:
    """Last decision per Deployment and the settings in use, for humans."""
    decisions = scheduler.last_decisions if scheduler else {}
    regions = scheduler.last_regions if scheduler else {}
    return {
        "settings": {
            "carbon_service_url": CARBON_SERVICE_URL,
            "loop_seconds": LOOP_SECONDS,
            "min_score_gap": MIN_SCORE_GAP,
            "min_stay_seconds": MIN_STAY_SECONDS,
            "max_moves_per_round": MAX_MOVES_PER_ROUND,
            "namespace": NAMESPACE,
        },
        "decisions": {
            name: {"region": regions.get(name), "target": d.target, "reason": d.reason}
            for name, d in decisions.items()
        },
    }
