"""The AI part (decision 042): an Isolation Forest, trained fresh on every scan, finds the rows
that look unlike the others; a row becomes a warning only when it is unusual the bad way."""

from dataclasses import dataclass

import numpy as np
from sklearn.ensemble import IsolationForest

from app.features import Row

RANDOM_STATE = 42  # the same rows give the same flags (testable, explainable)
TREES = 200
MIN_ROWS = 20  # fewer: no "normal" to compare with, nothing is flagged

# "The bad way": thresholds a teacher would agree with (decision 042, README -> Model).
WORSE_THAN_CLASS = -0.15  # rate_vs_class at or below
DROPPED = -0.25  # drop at or below
STREAK = 2  # missed in a row, at least
WEEKDAY_GAP = 0.4  # weekday_gap at or above
LATE_MINUTES = 7.0  # average lateness at or above


@dataclass(frozen=True)
class Flag:
    row: Row
    score: float  # IsolationForest decision_function: below 0 = outlier, lower = stranger


def bad_way(row: Row) -> bool:
    """Unusual is not enough: perfect attendance is unusual too, and never a warning."""
    return (
        row.rate_vs_class <= WORSE_THAN_CLASS
        or row.drop <= DROPPED
        or row.streak >= STREAK
        or row.weekday_gap >= WEEKDAY_GAP
        or row.late >= LATE_MINUTES
    )


def find(rows: list[Row], contamination: float) -> list[Flag]:
    """The outliers that point the bad way, strangest first."""
    if len(rows) < MIN_ROWS:
        return []
    # The forest's random sample depends on the row order. Order by the figures only, never by an
    # id: the same attendance then gives the same flags on every cluster (ids differ per cluster).
    rows = sorted(rows, key=lambda row: (row.vector(), row.sessions))
    matrix = np.array([row.vector() for row in rows])
    forest = IsolationForest(
        n_estimators=TREES, contamination=contamination, random_state=RANDOM_STATE
    )
    labels = forest.fit_predict(matrix)
    scores = forest.decision_function(matrix)
    flags = [
        Flag(row, float(score))
        for row, label, score in zip(rows, labels, scores, strict=True)
        if label == -1 and bad_way(row)
    ]
    return sorted(flags, key=lambda flag: flag.score)
