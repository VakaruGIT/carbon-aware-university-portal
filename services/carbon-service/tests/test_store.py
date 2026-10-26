import pytest

from app.energy_fetch import EnergyChartsError, RateLimitedError
from app.store import Region, Store

REGIONS = {"west": Region("fr", "FR"), "south": Region("es", "ES")}


class FakeClient:
    """Stands in for EnergyChartsClient. Set `fail` to an exception to simulate errors."""

    def __init__(self) -> None:
        self.nuclear_mw = {"fr": 100.0, "es": 100.0}
        self.gas_mw = {"fr": 0.0, "es": 100.0}
        self.fail: Exception | None = None
        self.calls = 0

    def public_power(self, country: str) -> dict:
        self.calls += 1
        if self.fail:
            raise self.fail
        return {
            "unix_seconds": [0],
            "production_types": [
                {"name": "Nuclear", "data": [self.nuclear_mw[country]]},
                {"name": "Fossil gas", "data": [self.gas_mw[country]]},
            ],
        }

    def price(self, zone: str) -> dict:
        return {"unix_seconds": [0], "price": [50.0]}


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def setup():
    client, clock = FakeClient(), Clock()
    return Store(REGIONS, client, clock=clock), client, clock


def rows(store: Store) -> dict:
    return {r["region"]: r for r in store.snapshot()["regions"]}


def test_live_values_and_best_region(setup):
    store, _, _ = setup
    assert store.refresh("west") and store.refresh("south")
    snap = store.snapshot()
    assert snap["best_region"] == "west"  # west 12 g vs south 251 g, same price
    assert rows(store)["west"]["carbon_gco2_kwh"] == pytest.approx(12)
    assert rows(store)["west"]["source"] == "live"


def test_api_failure_keeps_cached_value_and_age_grows(setup):
    store, client, clock = setup
    store.refresh("west")
    clock.now += 900
    client.fail = EnergyChartsError("down")
    assert store.refresh("west") is False
    west = rows(store)["west"]
    assert west["source"] == "cache"
    assert west["carbon_gco2_kwh"] == pytest.approx(12)  # old value still served
    assert west["data_age_seconds"] == 900


def test_rate_limit_pauses_calls_until_retry_after(setup):
    store, client, clock = setup
    client.fail = RateLimitedError(retry_after=120)
    store.refresh("west")
    client.fail, calls = None, client.calls
    clock.now += 60
    assert store.refresh("west") is False  # still blocked: no API call made
    assert client.calls == calls
    clock.now += 61
    assert store.refresh("west") is True


def test_no_data_yet_is_null_and_not_ranked(setup):
    store, _, _ = setup
    store.refresh("west")
    south = rows(store)["south"]
    assert south["carbon_gco2_kwh"] is None and south["source"] is None
    assert store.snapshot()["best_region"] == "west"


def test_override_beats_live_data_until_cleared(setup):
    store, _, _ = setup
    store.refresh("west")
    store.refresh("south")
    store.set_override(
        {
            "south": {"carbon_gco2_kwh": 1, "price_eur_mwh": 1},
            "west": {"carbon_gco2_kwh": 900, "price_eur_mwh": 900},
        }
    )
    assert store.snapshot()["best_region"] == "south"
    assert rows(store)["south"]["source"] == "override"

    store.clear_override()
    assert store.snapshot()["best_region"] == "west"
    assert rows(store)["south"]["source"] == "live"


def test_override_unknown_region_is_rejected(setup):
    store, _, _ = setup
    with pytest.raises(ValueError):
        store.set_override({"mars": {"carbon_gco2_kwh": 1, "price_eur_mwh": 1}})
