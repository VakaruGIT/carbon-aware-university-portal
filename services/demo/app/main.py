"""demo HTTP API. Docs: services/demo/README.md."""

import os
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, generate_latest

from app import load, tracing
from app.api import router as showcase_router

CPU_LOAD = float(os.getenv("CPU_LOAD", "0.1"))
POD_NAME = os.getenv("POD_NAME", "local")  # set by Kubernetes (Downward API)
NODE_NAME = os.getenv("NODE_NAME", "local")
STARTED = time.time()

INFO = Gauge("demo_info", "Where this pod runs (always 1)", ["pod", "node"])
REQUESTS = Counter("demo_requests_total", "HTTP requests served", ["path"])
BUSY = Counter("demo_busy_seconds_total", "CPU time spent by the load loop")
INFO.labels(pod=POD_NAME, node=NODE_NAME).set(1)

KNOWN_PATHS = {"/", "/health", "/metrics", "/api/where", "/api/showcase"}
STATIC = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start the CPU load thread with the app, stop it on shutdown."""
    stop = threading.Event()
    threading.Thread(target=load.run, args=(CPU_LOAD, stop, BUSY.inc), daemon=True).start()
    yield
    stop.set()


app = FastAPI(title="demo", lifespan=lifespan)
tracing.setup(app, "demo")  # decision 049
app.include_router(showcase_router)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.middleware("http")
async def count_requests(request: Request, call_next):
    path = request.url.path if request.url.path in KNOWN_PATHS else "other"
    REQUESTS.labels(path=path).inc()
    return await call_next(request)


@app.get("/", include_in_schema=False)
def page() -> FileResponse:
    """The showcase page (decision 016)."""
    return FileResponse(STATIC / "index.html")


@app.get("/api/where")
def where() -> dict:
    """Which pod and node answered. Curl this during a region move."""
    return {"pod": POD_NAME, "node": NODE_NAME, "uptime_seconds": round(time.time() - STARTED)}


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness/readiness check for Kubernetes probes."""
    return {"status": "ok"}


@app.get("/metrics")
def metrics() -> Response:
    """Prometheus scrape endpoint."""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
