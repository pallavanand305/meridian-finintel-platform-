"""Population Stability Index (PSI) drift detection and calibration error."""

from __future__ import annotations

import math
from collections import Counter

DRIFT_THRESHOLD = 0.2


def _psi(expected: list[float], actual: list[float], *, epsilon: float = 1e-6) -> float:
    total = 0.0
    for exp, act in zip(expected, actual, strict=False):
        total += (act - exp) * math.log((act + epsilon) / (exp + epsilon))
    return total


def categorical_distribution(labels: list[str]) -> dict[str, float]:
    counts = Counter(labels)
    n = sum(counts.values()) or 1
    return {label: count / n for label, count in counts.items()}


def psi_categorical(expected: list[str], actual: list[str]) -> float:
    exp = categorical_distribution(expected)
    act = categorical_distribution(actual)
    labels = sorted(set(exp) | set(act))
    return round(
        _psi([exp.get(label, 0.0) for label in labels], [act.get(label, 0.0) for label in labels]),
        6,
    )


def psi_numeric(expected: list[float], actual: list[float], *, bins: int = 10) -> float:
    if not expected or not actual:
        return 0.0
    low = min(min(expected), min(actual))
    high = max(max(expected), max(actual))
    if high == low:
        return 0.0
    width = (high - low) / bins

    def bucket(value: float) -> int:
        return min(int((value - low) / width), bins - 1)

    exp_counts = Counter(bucket(v) for v in expected)
    act_counts = Counter(bucket(v) for v in actual)
    n_exp = len(expected)
    n_act = len(actual)
    exp = [exp_counts.get(i, 0) / n_exp for i in range(bins)]
    act = [act_counts.get(i, 0) / n_act for i in range(bins)]
    return round(_psi(exp, act), 6)


def drift_report(expected_labels: list[str], actual_labels: list[str]) -> dict:
    psi = psi_categorical(expected_labels, actual_labels)
    return {
        "psi": psi,
        "drifted": psi > DRIFT_THRESHOLD,
        "threshold": DRIFT_THRESHOLD,
        "expected": categorical_distribution(expected_labels),
        "actual": categorical_distribution(actual_labels),
    }


def expected_calibration_error(
    confidences: list[float], correct: list[bool], *, bins: int = 10
) -> float:
    if not confidences:
        return 0.0
    total = 0.0
    n = len(confidences)
    for i in range(bins):
        low, high = i / bins, (i + 1) / bins
        members = [
            (c, ok)
            for c, ok in zip(confidences, correct, strict=False)
            if (low <= c < high) or (i == bins - 1 and c == 1.0)
        ]
        if not members:
            continue
        avg_conf = sum(c for c, _ in members) / len(members)
        accuracy = sum(1 for _, ok in members if ok) / len(members)
        total += (len(members) / n) * abs(avg_conf - accuracy)
    return round(total, 6)
