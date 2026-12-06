"""Risk and sentiment tagging backend.

Uses the trained :class:`ml.training.model.RiskClassifier` promoted through the
MLflow gates when its artifact is present in the local registry, and otherwise
falls back to a transparent lexicon heuristic. The fallback keeps the endpoint
deterministic, dependency-light and always available (mirrors the embedding
backend's graceful degradation strategy).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from libs.common.config import Settings, get_settings
from libs.common.logging import get_logger
from libs.schemas.models import RiskLabel, SentimentLabel

log = get_logger(__name__)

# Terms are matched case-insensitively; multi-word phrases are supported.
_HIGH_RISK_TERMS: tuple[str, ...] = (
    "fraud",
    "investigation",
    "lawsuit",
    "litigation",
    "bankruptcy",
    "going concern",
    "material weakness",
    "impairment",
    "recall",
    "sanction",
    "data breach",
    "cyberattack",
    "cyber attack",
    "default",
    "shortage",
    "disruption",
    "regulatory penalty",
    "restatement",
    "delisting",
)
_MEDIUM_RISK_TERMS: tuple[str, ...] = (
    "risk",
    "uncertainty",
    "volatility",
    "competition",
    "depends on",
    "exposure",
    "decline",
    "pressure",
    "constraint",
    "regulatory",
    "supply chain",
    "foreign exchange",
    "inflation",
    "interest rate",
    "tariff",
)
_NEGATIVE_TERMS: tuple[str, ...] = (
    "decline",
    "decrease",
    "loss",
    "losses",
    "fell",
    "fall",
    "weak",
    "negative",
    "adverse",
    "litigation",
    "impairment",
    "shortage",
    "disruption",
    "penalty",
    "fraud",
    "down",
)
_POSITIVE_TERMS: tuple[str, ...] = (
    "growth",
    "increase",
    "improved",
    "improvement",
    "strong",
    "positive",
    "record",
    "expanded",
    "profit",
    "grew",
    "rise",
    "gain",
    "margin expansion",
)


def _hits(text: str, terms: tuple[str, ...]) -> int:
    lowered = text.lower()
    return sum(1 for term in terms if term in lowered)


def _confidence(hits: int, *, base: float, step: float, ceiling: float = 0.99) -> float:
    return round(min(ceiling, base + step * hits), 3)


def heuristic_tag(text: str) -> dict[str, Any]:
    """Deterministic lexicon-based risk/sentiment tagging."""
    high = _hits(text, _HIGH_RISK_TERMS)
    medium = _hits(text, _MEDIUM_RISK_TERMS)
    if high:
        risk_label = RiskLabel.HIGH
        risk_confidence = _confidence(high, base=0.62, step=0.08)
    elif medium:
        risk_label = RiskLabel.MEDIUM
        risk_confidence = _confidence(medium, base=0.55, step=0.07)
    else:
        risk_label = RiskLabel.LOW
        risk_confidence = 0.6

    negative = _hits(text, _NEGATIVE_TERMS)
    positive = _hits(text, _POSITIVE_TERMS)
    if negative > positive:
        sentiment_label = SentimentLabel.NEGATIVE
        sentiment_confidence = _confidence(negative, base=0.58, step=0.08)
    elif positive > negative:
        sentiment_label = SentimentLabel.POSITIVE
        sentiment_confidence = _confidence(positive, base=0.58, step=0.08)
    else:
        sentiment_label = SentimentLabel.NEUTRAL
        sentiment_confidence = 0.5

    return {
        "risk_label": risk_label,
        "risk_confidence": risk_confidence,
        "sentiment_label": sentiment_label,
        "sentiment_confidence": sentiment_confidence,
    }


class TaggingBackend:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._classifier: Any = None
        self._load_registry()

    @property
    def model_name(self) -> str:
        return self.settings.model_name

    @property
    def model_stage(self) -> str:
        return self.settings.model_stage

    @property
    def loaded_from_registry(self) -> bool:
        return self._classifier is not None

    def _load_registry(self) -> None:
        path = Path(self.settings.risk_model_path)
        if not path.is_file():
            log.info("risk_model_absent_using_heuristic", path=str(path))
            return
        try:
            from ml.training.model import RiskClassifier

            self._classifier = RiskClassifier.from_dict(json.loads(path.read_text("utf-8")))
            log.info("risk_model_loaded", path=str(path), stage=self.model_stage)
        except Exception as exc:  # noqa: BLE001 - degrade to heuristic
            log.warning("risk_model_load_failed", path=str(path), error=str(exc))

    def tag(self, text: str) -> dict[str, Any]:
        result = heuristic_tag(text)
        if self._classifier is not None:
            try:
                probs = self._classifier.predict_proba(text)
                label = max(probs, key=probs.get)
                result["risk_label"] = RiskLabel(label)
                result["risk_confidence"] = round(float(probs[label]), 3)
            except Exception as exc:  # noqa: BLE001 - keep heuristic result
                log.warning("risk_model_infer_failed", error=str(exc))
        return result

    def tag_many(self, texts: list[str]) -> list[dict[str, Any]]:
        return [self.tag(text) for text in texts]

    def ready(self) -> bool:
        return True
