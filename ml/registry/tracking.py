"""Optional MLflow experiment tracking (never required for tests/local)."""

from __future__ import annotations

from typing import Any

from libs.common.logging import get_logger

log = get_logger(__name__)


def log_training_run(
    *,
    metrics: dict[str, Any],
    params: dict[str, Any],
    model: dict[str, Any],
    tracking_uri: str = "file:./mlruns",
    run_name: str = "risk-tagger",
) -> str | None:
    try:
        import mlflow
    except Exception as exc:  # noqa: BLE001
        log.warning("mlflow_unavailable", error=str(exc))
        return None
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment("meridian-risk")
    with mlflow.start_run(run_name=run_name) as run:
        mlflow.log_params(
            {k: v for k, v in params.items() if isinstance(v, (int, float, str, bool))}
        )
        mlflow.log_metrics({k: float(v) for k, v in metrics.items() if isinstance(v, (int, float))})
        mlflow.log_dict(model, "model.json")
        mlflow.log_dict({"metrics": metrics, "params": params}, "evaluation.json")
        return run.info.run_id
