"""Energy and CO2 of one scan, measured with CodeCarbon (decision 047).

Offline mode, nothing written to files, no network: CodeCarbon measures (RAPL) or estimates (CPU
power and load) the energy; the grams use our own carbon intensity of the region the scan runs
in. A failure inside CodeCarbon never stops a scan: the measurement is then empty."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

log = logging.getLogger("anomaly-service")


@dataclass
class Measurement:
    energy_kwh: float | None = None
    emissions_g: float | None = None


def start_tracker(carbon_g_per_kwh: float | None):
    """A started CodeCarbon tracker. Its own country data is not used: the intensity is forced."""
    from codecarbon import OfflineEmissionsTracker  # heavy import, only when a scan runs

    tracker = OfflineEmissionsTracker(
        project_name="anomaly-scan",
        output_methods=[],
        log_level="error",
        tracking_mode="process",
        measure_power_secs=1,
        allow_multiple_runs=True,
        force_carbon_intensity_g_co2e_kwh=carbon_g_per_kwh,
    )
    tracker.start()
    return tracker


@contextmanager
def measure(carbon_g_per_kwh: float | None) -> Iterator[Measurement]:
    """Measure the block. Without a carbon intensity only the energy is filled in."""
    result = Measurement()
    try:
        tracker = start_tracker(carbon_g_per_kwh)
    except Exception as error:  # CodeCarbon must never stop a scan
        log.warning("CodeCarbon did not start: %s", error.__class__.__name__)
        yield result
        return
    try:
        yield result
    finally:
        try:
            tracker.stop()
            energy = float(tracker.final_emissions_data.energy_consumed)
            result.energy_kwh = energy
            if carbon_g_per_kwh is not None:
                result.emissions_g = energy * carbon_g_per_kwh
        except Exception as error:
            log.warning("CodeCarbon did not measure: %s", error.__class__.__name__)
