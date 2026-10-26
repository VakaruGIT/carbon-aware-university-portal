import httpx
import pytest

from app.energy_charts import (
    EnergyChartsClient,
    EnergyChartsError,
    RateLimitedError,
    current_price,
)


def fake_api(status: int, json: dict | None = None, headers: dict | None = None):
    """EnergyChartsClient that never touches the internet."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=json, headers=headers)

    transport = httpx.MockTransport(handler)
    return EnergyChartsClient(client=httpx.Client(transport=transport, base_url="http://x"))


def test_current_price_skips_future_slots():
    data = {"unix_seconds": [1000, 2000, 3000], "price": [50.0, 60.0, 999.0]}
    assert current_price(data, now=2500) == (2000, 60.0)


def test_current_price_skips_missing_values_and_handles_no_data():
    assert current_price({"unix_seconds": [1000, 2000], "price": [50.0, None]}, now=5000) == (
        1000,
        50.0,
    )
    assert current_price({"unix_seconds": [9000], "price": [50.0]}, now=5000) is None


def test_ok_response_returns_json():
    assert fake_api(200, json={"price": [1]}).price("FR") == {"price": [1]}


def test_429_raises_rate_limited_with_retry_after():
    with pytest.raises(RateLimitedError) as err:
        fake_api(429, headers={"Retry-After": "120"}).price("FR")
    assert err.value.retry_after == 120


def test_server_error_raises():
    with pytest.raises(EnergyChartsError):
        fake_api(500).public_power("fr")
