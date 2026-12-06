"""Train, evaluate, gate, and optionally register the risk classifier."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

from libs.common.config import get_settings
from libs.common.logging import configure_logging
from ml.datasets.risk_sentiment import build_dataset, split
from ml.evaluation.classification import confusion, macro_f1
from ml.evaluation.grounding_eval import run_grounding_eval
from ml.evaluation.injection_eval import run_injection_eval
from ml.registry.registry import FileModelRegistry, evaluate_gates
from ml.registry.tracking import log_training_run
from ml.training.model import RiskClassifier


async def train_and_evaluate(
    *,
    seed: int = 7,
    register: bool = False,
    registry_root: str | Path = "artifacts/registry",
    tracking_uri: str | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    samples = build_dataset(seed=seed)
    train, test = split(samples, seed=seed + 1)
    model = RiskClassifier.train(train)
    gold = [s.label for s in test]
    predicted = [model.predict(s.text) for s in test]
    classifier_metrics = {
        "macro_f1": round(macro_f1(gold, predicted), 4),
        "confusion": confusion(gold, predicted),
    }
    grounding = await run_grounding_eval()
    injection = run_injection_eval()
    metrics = {
        "macro_f1": classifier_metrics["macro_f1"],
        "citation_precision": grounding["citation_precision"],
        "injection_detection": injection["injection_detection"],
        "injection_false_positive": injection["injection_false_positive"],
        "eval_cases": len(test) + grounding["cases"] + injection["cases"],
        "answer_rate": grounding["answer_rate"],
    }
    gates = evaluate_gates(metrics)
    params = {
        "seed": seed,
        "train_size": len(train),
        "test_size": len(test),
        "model": "hashed-logreg",
    }
    registry_result = None
    if register:
        registry = FileModelRegistry(registry_root)
        metadata = registry.log_model(
            settings.model_name,
            model.to_dict(),
            metrics=metrics,
            params=params,
        )
        registry_result = metadata
        if gates.passed:
            registry_result = registry.promote(settings.model_name, metadata["version"])
    run_id = None
    if tracking_uri:
        run_id = log_training_run(
            metrics=metrics,
            params=params,
            model=model.to_dict(),
            tracking_uri=tracking_uri,
        )
    return {
        "params": params,
        "classifier": classifier_metrics,
        "grounding": grounding,
        "injection": injection,
        "metrics": metrics,
        "gates": {
            "passed": gates.passed,
            "checks": gates.checks,
            "reasons": gates.reasons,
        },
        "registry": registry_result,
        "mlflow_run_id": run_id,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ml.training.train")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--register", action="store_true")
    parser.add_argument("--registry-root", default="artifacts/registry")
    parser.add_argument("--tracking-uri", default=None)
    parser.add_argument("--report", default="artifacts/evaluation/report.json")
    args = parser.parse_args(argv)
    configure_logging("ml-training")
    report = asyncio.run(
        train_and_evaluate(
            seed=args.seed,
            register=args.register,
            registry_root=args.registry_root,
            tracking_uri=args.tracking_uri,
        )
    )
    print(json.dumps(report, indent=2))
    if args.report:
        path = Path(args.report)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return 0 if report["gates"]["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
