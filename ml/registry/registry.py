"""Promotion gates and a filesystem model registry (MLflow-compatible contract).

A model is only promoted to Production if *all* quality/robustness gates pass.
The same gates run in CI (``make evaluate``) and in the promotion job, so a
regression in grounding or injection defence blocks deployment.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

DEFAULT_GATES: dict[str, float] = {
    "macro_f1": 0.75,
    "citation_precision": 0.90,
    "injection_detection": 0.90,
    "eval_cases": 20,
}


def _utc() -> str:
    return datetime.now(UTC).isoformat()


@dataclass
class GateResult:
    passed: bool
    checks: dict[str, dict[str, Any]] = field(default_factory=dict)
    reasons: list[str] = field(default_factory=list)


def evaluate_gates(metrics: dict[str, Any], gates: dict[str, float] | None = None) -> GateResult:
    gates = {**DEFAULT_GATES, **(gates or {})}
    checks: dict[str, dict[str, Any]] = {}
    reasons: list[str] = []
    for name, threshold in gates.items():
        value = metrics.get(name)
        ok = value is not None and float(value) >= float(threshold)
        checks[name] = {"value": value, "threshold": threshold, "passed": ok}
        if not ok:
            reasons.append(f"{name}={value} below required {threshold}")
    return GateResult(passed=not reasons, checks=checks, reasons=reasons)


class GateFailure(RuntimeError):
    pass


class FileModelRegistry:
    """Stores model JSON + metadata under ``root/name/version``."""

    def __init__(self, root: str | Path = "artifacts/registry") -> None:
        self.root = Path(root)

    def _versions(self, name: str) -> list[Path]:
        base = self.root / name
        if not base.exists():
            return []
        return sorted(
            [p for p in base.iterdir() if p.is_dir() and p.name.isdigit()],
            key=lambda p: int(p.name),
        )

    def log_model(
        self,
        name: str,
        model: dict[str, Any],
        *,
        metrics: dict[str, Any],
        params: dict[str, Any] | None = None,
        gates: dict[str, float] | None = None,
    ) -> dict[str, Any]:
        existing = self._versions(name)
        version = int(existing[-1].name) + 1 if existing else 1
        directory = self.root / name / str(version)
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "model.json").write_text(json.dumps(model), encoding="utf-8")
        result = evaluate_gates(metrics, gates)
        metadata = {
            "name": name,
            "version": version,
            "stage": "Staging",
            "created_at": _utc(),
            "metrics": metrics,
            "params": params or {},
            "gates": result.checks,
            "gate_reasons": result.reasons,
        }
        (directory / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        return metadata

    def promote(self, name: str, version: int, *, stage: str = "Production") -> dict[str, Any]:
        directory = self.root / name / str(version)
        metadata_path = directory / "metadata.json"
        if not metadata_path.exists():
            raise GateFailure(f"model {name}:{version} not found")
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        result = evaluate_gates(metadata["metrics"])
        if not result.passed:
            raise GateFailure("; ".join(result.reasons))
        for other in self._versions(name):
            other_meta_path = other / "metadata.json"
            if not other_meta_path.exists():
                continue
            other_meta = json.loads(other_meta_path.read_text(encoding="utf-8"))
            if other.name != str(version) and other_meta.get("stage") == stage:
                other_meta["stage"] = "Archived"
                other_meta_path.write_text(json.dumps(other_meta, indent=2), encoding="utf-8")
        metadata["stage"] = stage
        metadata["promoted_at"] = _utc()
        metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        return metadata

    def get(self, name: str, *, stage: str = "Production") -> dict[str, Any] | None:
        for version in reversed(self._versions(name)):
            metadata_path = version / "metadata.json"
            if not metadata_path.exists():
                continue
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            if metadata.get("stage") == stage:
                model = json.loads((version / "model.json").read_text(encoding="utf-8"))
                return {"metadata": metadata, "model": model}
        return None

    def list_versions(self, name: str) -> list[dict[str, Any]]:
        result = []
        for version in self._versions(name):
            path = version / "metadata.json"
            if path.exists():
                result.append(json.loads(path.read_text(encoding="utf-8")))
        return result
