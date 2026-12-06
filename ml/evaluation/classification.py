"""Classification metrics for risk labels."""

from __future__ import annotations

from ml.datasets.risk_sentiment import LABELS


def macro_f1(gold: list[str], predicted: list[str]) -> float:
    if not gold:
        return 0.0
    scores: list[float] = []
    for label in LABELS:
        tp = sum(1 for g, p in zip(gold, predicted, strict=False) if g == label and p == label)
        fp = sum(1 for g, p in zip(gold, predicted, strict=False) if g != label and p == label)
        fn = sum(1 for g, p in zip(gold, predicted, strict=False) if g == label and p != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        scores.append(f1)
    return sum(scores) / len(scores)


def confusion(gold: list[str], predicted: list[str]) -> dict[str, dict[str, int]]:
    matrix = {g: dict.fromkeys(LABELS, 0) for g in LABELS}
    for g, p in zip(gold, predicted, strict=False):
        matrix[g][p] += 1
    return matrix
