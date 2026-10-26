"""Steady CPU load, so the energy/gCO2 estimate has something to measure."""

import threading
import time
from collections.abc import Callable

SLICE_SECONDS = 0.1


def split_slice(cpu_load: float, slice_seconds: float = SLICE_SECONDS) -> tuple[float, float]:
    """Return (busy, idle) seconds for one slice. cpu_load is clamped to 0..1."""
    load = min(max(cpu_load, 0.0), 1.0)
    busy = load * slice_seconds
    return busy, slice_seconds - busy


def run(cpu_load: float, stop: threading.Event, on_busy: Callable[[float], None]) -> None:
    """Burn CPU for `busy` seconds, sleep `idle` seconds, repeat until `stop` is set."""
    busy, idle = split_slice(cpu_load)
    while not stop.is_set():
        start = time.perf_counter()
        while time.perf_counter() - start < busy:
            pass  # busy loop = CPU work
        on_busy(busy)
        stop.wait(idle)
