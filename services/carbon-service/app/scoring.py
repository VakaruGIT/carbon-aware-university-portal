"""Which region is best? Combine carbon and price into one score. Decision 006."""


def _normalise(values: dict[str, float]) -> dict[str, float]:
    """Min-max: lowest value -> 0, highest -> 1. All equal -> all 0."""
    low, high = min(values.values()), max(values.values())
    if high == low:
        return {region: 0.0 for region in values}
    return {region: (v - low) / (high - low) for region, v in values.items()}


def score_regions(
    carbon: dict[str, float | None],
    price: dict[str, float | None],
    carbon_weight: float = 0.7,
    price_weight: float = 0.3,
) -> dict[str, float | None]:
    """Return a score per region: lower is better.

    `score = carbon_weight * carbon_norm + price_weight * price_norm`.
    A region missing carbon or price gets None and is left out of the ranking.
    """
    complete = [r for r in carbon if carbon.get(r) is not None and price.get(r) is not None]
    scores: dict[str, float | None] = {r: None for r in carbon}
    if not complete:
        return scores

    carbon_norm = _normalise({r: carbon[r] for r in complete})
    price_norm = _normalise({r: price[r] for r in complete})
    for r in complete:
        scores[r] = carbon_weight * carbon_norm[r] + price_weight * price_norm[r]
    return scores


def best_region(scores: dict[str, float | None]) -> str | None:
    """Region with the lowest score, or None if no region has a score."""
    ranked = [(s, r) for r, s in scores.items() if s is not None]
    return min(ranked)[1] if ranked else None
