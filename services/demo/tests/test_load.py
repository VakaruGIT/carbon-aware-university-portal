import pytest

from app.load import split_slice


@pytest.mark.parametrize(
    ("cpu_load", "busy", "idle"),
    [
        (0.1, 0.01, 0.09),  # default: 10% busy
        (0.5, 0.05, 0.05),
        (0.0, 0.0, 0.1),  # no load
        (1.0, 0.1, 0.0),  # full core
        (-1, 0.0, 0.1),  # below 0 -> clamped to 0
        (5, 0.1, 0.0),  # above 1 -> clamped to 1
    ],
)
def test_split_slice(cpu_load, busy, idle):
    assert split_slice(cpu_load, 0.1) == (pytest.approx(busy), pytest.approx(idle))
