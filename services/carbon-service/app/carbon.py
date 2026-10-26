"""How 'dirty' is the electricity in this country right now?"""

# Lifecycle emission factors in gCO2eq/kWh, keyed by Energy-Charts series name.
# Series not listed here (load, trading, storage consumption, battery, shares,
# "Other renewables") are not counted.
EMISSION_FACTORS = {
    # fossil (dirty)
    "Fossil brown coal / lignite": 1050,
    "Fossil hard coal": 820,
    "Fossil coal-derived gas": 820,
    "Fossil oil": 650,
    "Fossil gas": 490,
    # other
    "Waste": 400,
    "Others": 400,
    "Biomass": 230,
    # clean
    "Solar": 45,
    "Geothermal": 38,
    "Hydro Run-of-River": 24,
    "Hydro water reservoir": 24,
    "Hydro pumped storage": 24,
    "Nuclear": 12,
    "Wind onshore": 11,
    "Wind offshore": 11,
}


def carbon_intensity(public_power: dict) -> tuple[int, float] | None:
    """Return (unix_seconds, gCO2/kWh) for the latest complete time slot.

    `public_power` is the JSON from Energy-Charts `/public_power`. A slot is complete
    when every counted series has a value there. A series with no value at all (data
    gap at the provider) is skipped, so it cannot block the whole country.
    Negative values count as 0. Returns None if no slot is complete or there is no
    generation.
    """
    times = public_power.get("unix_seconds") or []
    series = [
        (EMISSION_FACTORS[p["name"]], p["data"])
        for p in public_power.get("production_types", [])
        if p.get("name") in EMISSION_FACTORS and any(v is not None for v in p["data"])
    ]
    if not series:
        return None

    for i in range(len(times) - 1, -1, -1):
        values = [(factor, data[i]) for factor, data in series if i < len(data)]
        if len(values) < len(series) or any(v is None for _, v in values):
            continue
        total_mw = sum(max(v, 0) for _, v in values)
        if total_mw <= 0:
            continue
        weighted = sum(factor * max(v, 0) for factor, v in values)
        return times[i], weighted / total_mw
    return None
