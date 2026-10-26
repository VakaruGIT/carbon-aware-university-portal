import pytest

from app.carbon import carbon_intensity


def payload(times, **series):
    return {
        "unix_seconds": times,
        "production_types": [{"name": n, "data": d} for n, d in series.items()],
    }


def test_known_mix_gives_expected_intensity():
    # 100 MW nuclear (12) + 100 MW gas (490) -> (1200 + 49000) / 200 = 251
    data = {
        "unix_seconds": [1000],
        "production_types": [
            {"name": "Nuclear", "data": [100]},
            {"name": "Fossil gas", "data": [100]},
            # not generation -> ignored
            {"name": "Load", "data": [5000]},
            {"name": "Cross border electricity trading", "data": [-300]},
            {"name": "Hydro pumped storage consumption", "data": [-50]},
        ],
    }
    assert carbon_intensity(data) == (1000, pytest.approx(251))


def test_negative_values_count_as_zero():
    data = payload([1000], **{"Nuclear": [100], "Fossil gas": [100], "Solar": [-5]})
    assert carbon_intensity(data) == (1000, pytest.approx(251))


def test_uses_latest_complete_slot():
    # last slot has a missing gas value -> fall back to the slot before
    data = payload([1000, 2000], **{"Nuclear": [100, 100], "Fossil gas": [100, None]})
    assert carbon_intensity(data) == (1000, pytest.approx(251))


def test_series_without_any_data_is_skipped():
    # Seen live: German solar was null in every slot -> must not block the country
    data = payload(
        [1000, 2000],
        **{"Nuclear": [100, 100], "Fossil gas": [100, 100], "Solar": [None, None]},
    )
    assert carbon_intensity(data) == (2000, pytest.approx(251))


def test_no_usable_data_returns_none():
    assert carbon_intensity(payload([1000], **{"Load": [5000]})) is None
    assert carbon_intensity(payload([1000], **{"Nuclear": [None]})) is None
    assert carbon_intensity(payload([1000], **{"Nuclear": [0]})) is None
