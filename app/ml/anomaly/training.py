"""Isolation Forest training and synthetic evaluation."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


def train_anomaly_model(
    features: pd.DataFrame,
    artifact_dir: str | Path,
    contamination: float = 0.05,
    synthetic: bool = False,
    training_start: str | None = None,
    training_end: str | None = None,
) -> dict[str, Any]:
    if features.empty:
        raise ValueError("insufficient attendance features for anomaly training")
    if len(features) < 20:
        raise ValueError("at least 20 attendance records are required")
    if contamination <= 0 or contamination >= 0.5:
        raise ValueError("contamination must be between 0 and 0.5")

    pipeline = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            (
                "isolation_forest",
                IsolationForest(
                    n_estimators=int(os.getenv("ANOMALY_N_ESTIMATORS", "200")),
                    contamination=contamination,
                    random_state=42,
                    n_jobs=-1,
                ),
            ),
        ]
    )
    pipeline.fit(features)

    artifact_path = Path(artifact_dir)
    artifact_path.mkdir(parents=True, exist_ok=True)
    model_file = artifact_path / "model.joblib"
    joblib.dump(
        {
            "model_name": "IsolationForest",
            "pipeline": pipeline,
            "feature_names": list(features.columns),
            "target": "attendance_anomaly",
            "synthetic": synthetic,
        },
        model_file,
    )

    scores = pipeline.decision_function(features)
    predictions = pipeline.predict(features)
    metadata = {
        "model_name": "IsolationForest",
        "model_version": "1",
        "training_timestamp": datetime.now(UTC).isoformat(),
        "feature_names": list(features.columns),
        "training_data_period": {
            "start": training_start,
            "end": training_end,
        },
        "contamination": contamination,
        "scaler": "StandardScaler",
        "model_parameters": {
            "n_estimators": int(os.getenv("ANOMALY_N_ESTIMATORS", "200")),
            "random_state": 42,
            "n_jobs": -1,
        },
        "dataset_source": "synthetic" if synthetic else "real",
        "training_data_source": "synthetic" if synthetic else "real_mongo",
        "production_approved": False,
        "artifact_checksum": hashlib.sha256(model_file.read_bytes()).hexdigest(),
        "evaluation": {
            "flagged_records": int(np.sum(predictions == -1)),
            "flagged_percentage": float(np.mean(predictions == -1) * 100.0),
            "score_min": float(np.min(scores)),
            "score_max": float(np.max(scores)),
        },
    }
    (artifact_path / "metadata.json").write_text(
        json.dumps(metadata, indent=2),
        encoding="utf-8",
    )
    return metadata
