import pytest

from app.scoring import best_region, score_regions


def test_weights_and_normalisation():
    # carbon: west 0, central 1, south 0.5 | price: west 1, central 0, south 0
    carbon = {"west": 50, "central": 450, "south": 250}
    price = {"west": 100, "central": 60, "south": 60}
    scores = score_regions(carbon, price)
    assert scores["west"] == pytest.approx(0.3)  # 0.7*0 + 0.3*1
    assert scores["central"] == pytest.approx(0.7)  # 0.7*1 + 0.3*0
    assert scores["south"] == pytest.approx(0.35)  # 0.7*0.5 + 0.3*0
    assert best_region(scores) == "west"


def test_all_equal_values_score_zero():
    scores = score_regions({"west": 100, "south": 100}, {"west": 50, "south": 50})
    assert scores == {"west": 0.0, "south": 0.0}


def test_region_with_missing_data_is_excluded():
    carbon = {"west": 50, "central": None, "south": 250}
    price = {"west": 100, "central": 60, "south": 60}
    scores = score_regions(carbon, price)
    assert scores["central"] is None
    assert best_region(scores) == "west"  # west 0.3, south 0.7


def test_no_data_at_all():
    scores = score_regions({"west": None}, {"west": None})
    assert scores == {"west": None}
    assert best_region(scores) is None
