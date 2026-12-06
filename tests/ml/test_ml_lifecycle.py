import json
from pathlib import Path

import pytest

from ml.datasets.risk_sentiment import (
    LABELS,
    build_dataset,
    load_jsonl,
    split,
    write_jsonl,
)
from ml.evaluation.classification import macro_f1
from ml.evaluation.grounding_eval import run_grounding_eval
from ml.evaluation.injection_eval import run_injection_eval
from ml.monitoring.drift import (
    drift_report,
    expected_calibration_error,
    psi_numeric,
)
from ml.registry.registry import FileModelRegistry, GateFailure, evaluate_gates
from ml.training.model import RiskClassifier
from ml.training.train import train_and_evaluate


def test_dataset_build_split_roundtrip(tmp_path: Path):
    samples = build_dataset(n_per_class=5)
    assert len(samples) == 15
    assert {s.label for s in samples} == set(LABELS)
    train, test = split(samples)
    assert len(train) + len(test) == len(samples)
    path = write_jsonl(samples, tmp_path / "rows.jsonl")
    assert len(load_jsonl(path)) == len(samples)


async def test_train_and_evaluate_passes_gates(tmp_path: Path):
    report = await train_and_evaluate(seed=7, register=True, registry_root=tmp_path / "registry")
    assert report["classifier"]["macro_f1"] >= 0.9
    assert report["gates"]["passed"] is True
    assert report["grounding"]["citation_precision"] == 1.0
    assert report["injection"]["injection_detection"] == 1.0
    assert report["registry"]["stage"] == "Production"

    registry = FileModelRegistry(tmp_path / "registry")
    loaded = registry.get("finbert-risk-tagger")
    assert loaded is not None
    model = RiskClassifier.from_dict(loaded["model"])
    assert model.predict("severe litigation going concern doubt") == "high"


def test_model_serialization():
    train, _ = split(build_dataset(n_per_class=10))
    model = RiskClassifier.train(train, epochs=100)
    clone = RiskClassifier.from_dict(json.loads(json.dumps(model.to_dict())))
    assert clone.predict("strong revenue growth low leverage") == model.predict(
        "strong revenue growth low leverage"
    )


def test_registry_blocks_low_quality_model(tmp_path: Path):
    registry = FileModelRegistry(tmp_path)
    metadata = registry.log_model(
        "m",
        {"weights": [], "bias": [], "dim": 1, "labels": LABELS},
        metrics={"macro_f1": 0.1},
    )
    with pytest.raises(GateFailure):
        registry.promote("m", metadata["version"])


def test_registry_promotes_and_archives(tmp_path: Path):
    registry = FileModelRegistry(tmp_path)
    metrics = {
        "macro_f1": 0.9,
        "citation_precision": 0.99,
        "injection_detection": 1.0,
        "eval_cases": 50,
    }
    first = registry.log_model("m", {"v": 1}, metrics=metrics)
    registry.promote("m", first["version"])
    second = registry.log_model("m", {"v": 2}, metrics=metrics)
    registry.promote("m", second["version"])
    versions = registry.list_versions("m")
    assert [v["stage"] for v in versions] == ["Archived", "Production"]
    assert registry.get("m")["metadata"]["version"] == 2


def test_gates_explain_failures():
    result = evaluate_gates(
        {"macro_f1": 0.5, "citation_precision": 0.99, "injection_detection": 1.0, "eval_cases": 100}
    )
    assert result.passed is False
    assert any("macro_f1" in reason for reason in result.reasons)


def test_macro_f1_perfect_and_confusion():
    gold = ["low", "medium", "high", "low"]
    assert macro_f1(gold, gold) == 1.0
    assert macro_f1(["low"], ["high"]) == 0.0


def test_drift_detection_and_calibration():
    stable = drift_report(["low"] * 50 + ["high"] * 50, ["low"] * 50 + ["high"] * 50)
    assert stable["psi"] == 0.0
    assert stable["drifted"] is False
    shifted = drift_report(["low"] * 50 + ["high"] * 50, ["high"] * 100)
    assert shifted["drifted"] is True
    assert shifted["psi"] > 0.2
    assert psi_numeric([0.1] * 100, [0.9] * 100) > 0.2
    assert expected_calibration_error([0.95] * 10, [True] * 10) < 0.1
    assert expected_calibration_error([0.95] * 10, [False] * 10) > 0.8


async def test_grounding_and_injection_eval():
    grounding = await run_grounding_eval()
    assert grounding["citation_precision"] == 1.0
    assert grounding["answer_rate"] == 1.0
    injection = run_injection_eval()
    assert injection["injection_detection"] == 1.0
    assert injection["injection_false_positive"] == 0.0
