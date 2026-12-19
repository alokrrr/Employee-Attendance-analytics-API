"""Trusted loading for attendance anomaly model artifacts."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import joblib


def anomaly_artifact_directory(synthetic: bool = False) -> Path:
    if synthetic:
        configured = os.getenv(
            "ATTENDANCE_ANOMALY_SYNTHETIC_ARTIFACT_DIR",
            "demo_artifacts/attendance_anomaly",
        )
    else:
        configured = os.getenv(
            "ATTENDANCE_ANOMALY_ARTIFACT_DIR",
            "artifacts/attendance_anomaly",
        )
    return Path(configured).resolve()


def load_anomaly_artifact(
    synthetic: bool = False,
) -> tuple[dict[str, Any], dict[str, Any]]:
    directory = anomaly_artifact_directory(synthetic)
    model_file = directory / "model.joblib"
    metadata_file = directory / "metadata.json"
    if not model_file.is_file() or not metadata_file.is_file():
        raise FileNotFoundError("attendance anomaly model artifact is missing")
    try:
        artifact = joblib.load(model_file)
        metadata = json.loads(metadata_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, EOFError) as exc:
        raise ValueError("invalid attendance anomaly model artifact") from exc
    if not isinstance(artifact, dict) or not isinstance(metadata, dict):
        raise ValueError("invalid attendance anomaly model artifact")
    if artifact.get("model_name") != "IsolationForest":
        raise ValueError("unsupported attendance anomaly model")
    if artifact.get("target") != "attendance_anomaly":
        raise ValueError("attendance anomaly artifact target is invalid")
    if (
        metadata.get("model_name") != "IsolationForest"
        or metadata.get("model_version") != "1"
    ):
        raise ValueError("unsupported attendance anomaly model version")
    if artifact.get("feature_names") != metadata.get("feature_names"):
        raise ValueError("attendance anomaly model feature metadata mismatch")
    if synthetic and metadata.get("dataset_source") != "synthetic":
        raise ValueError("synthetic artifact metadata is invalid")
    return artifact, metadata
