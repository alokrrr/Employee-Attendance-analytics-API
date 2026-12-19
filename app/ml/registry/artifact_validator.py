"""Validation for trusted production ML artifacts."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import joblib

FORECAST_FEATURES = [
    "department",
    "day_of_week",
    "day_of_month",
    "month",
    "week_of_year",
    "lag_1",
    "rolling_7",
    "rolling_14",
    "rolling_30",
]
ANOMALY_FEATURES = [
    "work_hours",
    "late_minutes",
    "overtime_minutes",
    "missing_punch_in",
    "missing_punch_out",
    "punch_in_deviation_minutes",
    "punch_out_deviation_minutes",
    "invalid_timestamp_order",
]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_production_artifact(
    model_type: str,
    directory: Path,
) -> tuple[dict[str, Any], dict[str, Any], str]:
    model_file = directory / "model.joblib"
    metadata_file = directory / "metadata.json"
    if not model_file.is_file() or not metadata_file.is_file():
        raise FileNotFoundError("approved model artifact is missing")
    try:
        metadata = json.loads(metadata_file.read_text(encoding="utf-8"))
        artifact = joblib.load(model_file)
    except (OSError, json.JSONDecodeError, EOFError) as exc:
        raise ValueError("invalid model artifact") from exc
    if not isinstance(metadata, dict) or not isinstance(artifact, dict):
        raise ValueError("model artifact has an invalid structure")

    dataset_source = metadata.get("training_data_source")
    if dataset_source is None:
        dataset_source = metadata.get("dataset_source")
    if not isinstance(dataset_source, str):
        raise ValueError("training data source is missing")
    if dataset_source.lower() in {"synthetic", "demo", "test"}:
        raise ValueError("synthetic artifacts are not approved for production")
    if metadata.get("production_approved") is not True:
        raise ValueError("model metadata is not production approved")

    if model_type == "attendance_forecast":
        if artifact.get("model_name") not in {
            "RandomForestRegressor",
            "HistoricalBaseline",
        }:
            raise ValueError("unsupported forecast model")
        if artifact.get("target") != "department_daily_punch_in_count":
            raise ValueError("forecast target is incompatible")
    elif model_type == "attendance_anomaly":
        if artifact.get("model_name") != "IsolationForest":
            raise ValueError("unsupported anomaly model")
        if artifact.get("target") != "attendance_anomaly":
            raise ValueError("anomaly target is incompatible")
    else:
        raise ValueError("unknown model type")

    if not isinstance(metadata.get("model_version"), str):
        raise ValueError("model version is missing")
    feature_names = artifact.get("feature_names")
    if not isinstance(feature_names, list) or not feature_names:
        raise ValueError("model feature names are missing")

    expected = ANOMALY_FEATURES if model_type == "attendance_anomaly" else None
    if expected is not None and set(feature_names) != set(expected):
        raise ValueError("anomaly model feature names are incompatible")

    declared_checksum = metadata.get("artifact_checksum")
    if declared_checksum is not None:
        actual_checksum = sha256_file(model_file)
        if not isinstance(declared_checksum, str):
            raise ValueError("artifact checksum is invalid")
        if declared_checksum.lower() != actual_checksum:
            raise ValueError("artifact checksum mismatch")

    return artifact, metadata, sha256_file(model_file)
