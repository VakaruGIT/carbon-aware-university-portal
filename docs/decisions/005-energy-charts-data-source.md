# 005. Energy-Charts as carbon and price source

- Status: Accepted; the provider interfaces were not needed: carbon-service calls one client,
  `EnergyChartsClient`, and ENTSO-E would be a second client
- Date: 2026-10-20

## Context

Regions must be compared by **carbon intensity (gCO2/kWh)** and **electricity price
(EUR/MWh)**, live, for 3 European countries, at no cost.

Options checked (2026-10):

- Electricity Maps free tier: only 1 zone, no forecast.
- UK Carbon Intensity API: free and regional, but UK only and no prices.
- WattTime free tier: 1 US region.
- ENTSO-E: carbon (via generation mix) and prices for all of the EU, but needs a token
  approved by email (days).
- **Energy-Charts (Fraunhofer ISE)**: free, no key, CC BY 4.0, generation mix and
  day-ahead prices for FR, DE, ES and more.

## Decision

Use **Energy-Charts** (`https://api.energy-charts.info`) for both signals:

- Price: `GET /price?bzn=FR|DE-LU|ES` (EUR/MWh, 15-minute resolution).
- Generation mix: `GET /public_power?country=fr|de|es` (MW per source, 15-minute).
- Carbon intensity is **computed** from the generation mix:

  `gCO2/kWh = Σ(generation_source × factor_source) / Σ(generation_source)`

  Lifecycle emission factors (gCO2eq/kWh; IPCC AR5 medians, lignite/oil/waste from
  common literature values):

  | Source                                                           | Factor |
  | ---------------------------------------------------------------- | -----: |
  | Fossil brown coal / lignite                                      |   1050 |
  | Fossil hard coal                                                 |    820 |
  | Fossil coal-derived gas                                          |    820 |
  | Fossil oil                                                       |    650 |
  | Fossil gas                                                       |    490 |
  | Waste                                                            |    400 |
  | Biomass                                                          |    230 |
  | Others                                                           |    400 |
  | Solar                                                            |     45 |
  | Geothermal                                                       |     38 |
  | Hydro (run-of-river, water reservoir, pumped storage generation) |     24 |
  | Nuclear                                                          |     12 |
  | Wind (onshore / offshore)                                        |     11 |

  Series that are not generation (Load, Residual load, Renewable share, Cross border
  electricity trading, pumped-storage _consumption_, battery storage) are ignored.
  Negative values are ignored.

- Poll every **15 minutes**, calls staggered (API limit ≈ 2 requests/min per
  endpoint). On HTTP 429, respect `Retry-After`.
- Cache the last good value per region; expose its age as a metric.
- Hidden behind `CarbonProvider` / `PriceProvider` interfaces so ENTSO-E (or others)
  can be added later without changing the scoring.
- **Demo override**: an operator can force carbon/price values per region for the
  presentation. The override takes priority over live data until cleared.

## Why

- The only free source that gives both signals for the same EU countries today,
  without an account.
- Same source for both signals = consistent time base.

## Trade-offs / known limits

- Data lags about 2 hours behind real time.
- Imports/exports between countries are not counted (production-based intensity).
- Emission factors are averages, not plant-specific.
- Attribution must be shown: "Data: Energy-Charts.info (Fraunhofer ISE), prices:
  Bundesnetzagentur | SMARD.de, CC BY 4.0".
- If rate limits become a problem, contact Fraunhofer ISE or switch to ENTSO-E.
