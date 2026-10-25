"""carbon-service HTTP API. Docs: services/carbon-service/README.md."""

from fastapi import FastAPI

app = FastAPI(title="carbon-service")


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness/readiness check for Kubernetes probes."""
    return {"status": "ok"}
