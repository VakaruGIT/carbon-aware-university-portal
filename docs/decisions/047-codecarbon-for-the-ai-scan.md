# 047. CodeCarbon measures the energy of the AI scan

- Status: Accepted
- Date: 2026-11-28
- Changes [decision 042](042-anomaly-service.md): a run stores the region the scan ran in, not
  the best region. Adds a second energy estimate next to [decision 008](008-energy-estimation-not-kepler.md).

## Context

The AI scan (decision 042) waits for clean power, but nothing said how much energy and CO2 a scan
itself costs. The dashboard estimates energy per pod from CPU time (decision 008), averaged over
minutes, so a scan of a few seconds hardly shows. A run also stored the carbon of the _best_
region, which is not always the region where anomaly-service ran.

[CodeCarbon](https://codecarbon.io) is the common Python library for this: it measures the
energy of a block of code from RAPL (Intel and AMD power counters) when the machine allows it,
and estimates it from the CPU's power and load otherwise.

## Decision

1. **anomaly-service wraps each scan in CodeCarbon's `OfflineEmissionsTracker`** (process mode,
   nothing written to files, no network). CodeCarbon gives the energy in kWh.
2. **Our carbon intensity, not CodeCarbon's.** The tracker gets
   `force_carbon_intensity_g_co2e_kwh` = the live intensity of the region the scan runs in, from
   carbon-service. So the scan's grams use the same grid data as the rest of the platform, and no
   country is configured (rule 7).
3. **The region the scan runs in** comes from region-scheduler `GET /status` (the region of the
   Deployment `anomaly-service`). If the scheduler does not answer, the best region is stored.
4. **Stored and shown.** A run stores `energy_kwh` and `emissions_g` (new columns, migration
   0002); `GET /runs` returns them. Metrics `anomaly_scan_energy_kwh` and
   `anomaly_scan_emissions_grams` (last scan) feed a Grafana panel in the AI row. A failure inside
   CodeCarbon never stops a scan: the values are then empty.

## Why

- CodeCarbon is the tool people know for "how much CO2 did this code cost", and it measures the
  scan itself, not the whole pod over minutes.
- Offline mode with our own intensity: no call to an outside service, no country in the code,
  and one source of grid data for the whole project.
- Only the scan, not every service: the scan is the one piece of real computation. The web
  services idle most of the time; decision 008 covers them.

## Trade-offs

- In k3d on Docker there is often no access to RAPL. CodeCarbon then estimates from the CPU's
  rated power and load, the same kind of estimate as decision 008, so both are labelled
  estimates.
- One more dependency (CodeCarbon pulls pandas) makes the anomaly-service image larger.
- `GET /status` of the scheduler may be up to one loop (60 s) behind a move.
