"""Secure loading of approved local forecast artifacts."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import joblib


def artifact_directory() -> Path:
    configured = os.getenv(
        "ATTENDANCE_FORECAST_ARTIFACT_DIR",
        "artifacts/attendance_forecast",
    )
    return Path(configured).resolve()


def load_forecast_artifact() -> tuple[dict[str, Any], dict[str, Any]]:
    directory = artifact_directory()
    model_file = directory / "model.joblib"
    metadata_file = directory / "metadata.json"
    if not model_file.is_file() or not metadata_file.is_file():
        raise FileNotFoundError(
            "approved attendance forecast model artifact is missing"
        )
    try:
        metadata = json.loads(metadata_file.read_text(encoding="utf-8"))
        artifact = joblib.load(model_file)
    except (OSError, json.JSONDecodeError, EOFError) as exc:
        raise ValueError("invalid attendance forecast model artifact") from exc
    if not isinstance(metadata, dict) or not isinstance(artifact, dict):
        raise ValueError("invalid attendance forecast model artifact")
    if (
        metadata.get("target_definition") is None
        or artifact.get("target") != "department_daily_punch_in_count"
    ):
        raise ValueError("attendance forecast artifact metadata is incomplete")
    return artifact, metadata
