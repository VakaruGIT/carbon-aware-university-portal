"""The rotating code of decision 038: valid in its window and the next, nothing else."""

import uuid

import pytest
from conftest import QR_KEY

from app import codes

SESSION = uuid.UUID("2b6f0c1e-4d3a-4e55-9b0e-1a2f3c4d5e60")


def test_code_is_valid_now_and_one_window_later(clock):
    code, expires_in = codes.current(SESSION)
    assert expires_in == 10  # the clock starts at the beginning of a window
    assert codes.verify(code) == SESSION
    clock.advance(19.9)  # still the next window
    assert codes.verify(code) == SESSION


def test_code_expires_after_two_windows(clock):
    code, _ = codes.current(SESSION)
    clock.advance(20)
    assert codes.verify(code) is None


def test_code_changes_with_the_window_and_counts_down(clock):
    first, _ = codes.current(SESSION)
    clock.advance(7)
    same, expires_in = codes.current(SESSION)
    assert (same, expires_in) == (first, 3)
    clock.advance(3)
    assert codes.current(SESSION)[0] != first


def test_code_from_the_future_is_refused(clock):
    clock.advance(10)
    future, _ = codes.current(SESSION)
    clock.advance(-10)
    assert codes.verify(future) is None


def tamper(code: str, index: int, value: str) -> str:
    parts = code.split(".")
    parts[index] = value
    return ".".join(parts)


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(lambda c: tamper(c, 0, str(uuid.uuid4())), id="other session"),
        pytest.param(lambda c: tamper(c, 2, "A" + c.split(".")[2][1:]), id="changed mac"),
        pytest.param(lambda c: tamper(c, 1, str(int(c.split(".")[1]) - 1)), id="older window"),
        pytest.param(lambda c: c + ".x", id="four parts"),
        pytest.param(lambda c: tamper(c, 1, "１２"), id="non-ascii digits"),
        pytest.param(lambda c: tamper(c, 2, "é" + c.split(".")[2][1:]), id="non-ascii mac"),
        pytest.param(lambda c: tamper(c, 0, "not-a-uuid"), id="bad session id"),
        pytest.param(lambda c: c + "A" * 200, id="too long"),
        pytest.param(lambda c: "", id="empty"),
    ],
)
def test_tampered_codes_are_refused(clock, change):
    code, _ = codes.current(SESSION)
    assert codes.verify(change(code)) is None


def test_code_made_with_another_key_is_refused(clock, monkeypatch):
    own, _ = codes.current(SESSION)
    monkeypatch.setenv("QR_KEY", "another-key-" + "y" * 32)
    foreign, _ = codes.current(SESSION)
    monkeypatch.setenv("QR_KEY", QR_KEY)  # not undo(): that would also drop the fake clock
    assert codes.verify(own) == SESSION
    assert codes.verify(foreign) is None


def test_missing_or_short_key_stops_the_service(monkeypatch):
    from app import config

    monkeypatch.setenv("QR_KEY", "short")
    with pytest.raises(RuntimeError):
        config.qr_key()
    monkeypatch.delenv("QR_KEY")
    with pytest.raises(RuntimeError):
        config.qr_key()
