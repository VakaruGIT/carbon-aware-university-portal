"""Fetch fresh data: demo forwards to carbon-service and passes on its answer (decision 056)."""

import httpx
import pytest
from fastapi.testclient import TestClient

from app import api
from app.main import app

client = TestClient(app)  # no `with`: the CPU load thread is not started


def answer(status: int, body: dict, headers: dict | None = None):
    def post(url: str, timeout: float) -> httpx.Response:
        assert url.endswith("/refresh")
        return httpx.Response(status, json=body, headers=headers)

    return post


@pytest.mark.parametrize("state", ["started", "running"])
def test_refresh_passes_on_started_and_running(monkeypatch, state):
    monkeypatch.setattr(api.httpx, "post", answer(202, {"refresh": state}))
    response = client.post("/api/refresh")
    assert response.status_code == 202
    assert response.json() == {"refresh": state}


def test_refresh_passes_on_the_energy_charts_wait(monkeypatch):
    body = {"detail": "Energy-Charts asks to wait 300 s"}
    monkeypatch.setattr(api.httpx, "post", answer(429, body, {"Retry-After": "300"}))
    response = client.post("/api/refresh")
    assert response.status_code == 429
    assert response.headers["Retry-After"] == "300"


def test_refresh_without_carbon_service_is_502(monkeypatch):
    def down(url: str, timeout: float) -> httpx.Response:
        raise httpx.ConnectError("no route")

    monkeypatch.setattr(api.httpx, "post", down)
    assert client.post("/api/refresh").status_code == 502
