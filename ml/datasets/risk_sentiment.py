"""Deterministic synthetic risk-labelling dataset plus JSONL IO.

Real deployments replace ``build_dataset`` with human-labelled 10-K risk-factor
snippets; the schema (text, label) is identical so training code is unchanged.
"""

from __future__ import annotations

import json
import random
from dataclasses import asdict, dataclass
from pathlib import Path

LABELS = ["low", "medium", "high"]

_PHRASES = {
    "low": [
        "strong revenue growth",
        "low leverage",
        "stable operating margins",
        "record free cash flow",
        "robust customer demand",
        "investment grade balance sheet",
    ],
    "medium": [
        "moderate competition",
        "margin pressure",
        "some demand uncertainty",
        "integration costs",
        "foreign currency headwinds",
        "seasonal variability",
    ],
    "high": [
        "severe litigation",
        "going concern doubt",
        "supply chain disruption",
        "regulatory investigation",
        "liquidity crisis",
        "material impairment charges",
    ],
}

_FILLER = [
    "the company reported results",
    "management discussed operations",
    "in the fiscal year",
    "across reporting segments",
]


@dataclass
class Sample:
    text: str
    label: str


def build_dataset(n_per_class: int = 40, seed: int = 7) -> list[Sample]:
    rng = random.Random(seed)
    samples: list[Sample] = []
    for label in LABELS:
        for _ in range(n_per_class):
            chosen = rng.sample(_PHRASES[label], k=min(3, len(_PHRASES[label])))
            filler = rng.sample(_FILLER, k=2)
            text = "; ".join([*chosen, *filler]) + "."
            samples.append(Sample(text=text, label=label))
    rng.shuffle(samples)
    return samples


def split(samples: list[Sample], *, test_ratio: float = 0.25, seed: int = 11):
    rng = random.Random(seed)
    shuffled = list(samples)
    rng.shuffle(shuffled)
    cut = max(1, int(len(shuffled) * test_ratio))
    return shuffled[cut:], shuffled[:cut]


def write_jsonl(samples: list[Sample], path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for sample in samples:
            handle.write(json.dumps(asdict(sample)) + "\n")
    return path


def load_jsonl(path: str | Path) -> list[Sample]:
    rows: list[Sample] = []
    with Path(path).open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            data = json.loads(line)
            rows.append(Sample(text=str(data["text"]), label=str(data["label"])))
    return rows
