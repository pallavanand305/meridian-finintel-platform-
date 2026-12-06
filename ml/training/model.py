"""Dependency-light multinomial logistic regression over hashed token features.

Avoids heavyweight ML frameworks in CI/local while keeping the training
contract (fit / predict_proba / serialize) identical to the production model.
"""

from __future__ import annotations

import hashlib
import re

import numpy as np

from ml.datasets.risk_sentiment import LABELS, Sample

_TOKEN = re.compile(r"[a-z0-9]+")


def featurize(text: str, dim: int = 256) -> np.ndarray:
    vector = np.zeros(dim, dtype=np.float64)
    for token in _TOKEN.findall(text.lower()):
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
        index = int.from_bytes(digest[:4], "big") % dim
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vector[index] += sign
    norm = float(np.linalg.norm(vector))
    if norm:
        vector /= norm
    return vector


def _softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - logits.max(axis=1, keepdims=True)
    exp = np.exp(shifted)
    return exp / exp.sum(axis=1, keepdims=True)


class RiskClassifier:
    def __init__(self, weights: np.ndarray, bias: np.ndarray, *, dim: int = 256) -> None:
        self.weights = weights
        self.bias = bias
        self.dim = dim
        self.labels = LABELS

    @classmethod
    def train(
        cls,
        samples: list[Sample],
        *,
        dim: int = 256,
        epochs: int = 300,
        learning_rate: float = 1.0,
        l2: float = 1e-4,
    ) -> RiskClassifier:
        x = np.vstack([featurize(s.text, dim) for s in samples])
        y = np.array([LABELS.index(s.label) for s in samples])
        onehot = np.zeros((len(samples), len(LABELS)))
        onehot[np.arange(len(samples)), y] = 1.0
        weights = np.zeros((len(LABELS), dim))
        bias = np.zeros(len(LABELS))
        n = len(samples)
        for _ in range(epochs):
            probs = _softmax(x @ weights.T + bias)
            grad = (probs - onehot) / n
            weights -= learning_rate * (grad.T @ x + l2 * weights)
            bias -= learning_rate * grad.sum(axis=0)
        return cls(weights, bias, dim=dim)

    def predict_proba(self, text: str) -> dict[str, float]:
        vector = featurize(text, self.dim)
        probs = _softmax((vector @ self.weights.T + self.bias)[None, :])[0]
        return {label: float(p) for label, p in zip(self.labels, probs, strict=False)}

    def predict(self, text: str) -> str:
        probs = self.predict_proba(text)
        return max(probs, key=lambda label: probs[label])

    def to_dict(self) -> dict:
        return {
            "labels": self.labels,
            "dim": self.dim,
            "weights": self.weights.tolist(),
            "bias": self.bias.tolist(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> RiskClassifier:
        return cls(
            np.array(data["weights"], dtype=np.float64),
            np.array(data["bias"], dtype=np.float64),
            dim=int(data["dim"]),
        )
