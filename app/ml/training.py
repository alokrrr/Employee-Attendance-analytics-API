"""Chronological baseline and Random Forest training."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import pandas as pd
from sklearn.ensemble import RandomForestRegressor

from app.ml.dataset import TARGET_NAME
from app.ml.evaluation import (
    mean_absolute_error,
    root_mean_squared_error,
    symmetric_mean_absolute_percentage_error,
)
from app.ml.features import build_training_features, model_feature_frame

MINIMUM_DEPARTMENT_OBSERVATIONS = 30
MINIMUM_TOTAL_OBSERVATIONS = 60
MINIMUM_TEST_DATES = 7


def chronological_split(
    observations: pd.DataFrame,
    test_days: int = 14,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    unique_dates = sorted(observations["attendance_date"].unique())
    if len(unique_dates) <= test_days:
        raise ValueError(
            "insufficient historical data for a chronological train/test split"
        )
    cutoff = unique_dates[-test_days]
    train = observations[observations["attendance_date"] < cutoff]
    test = observations[observations["attendance_date"] >= cutoff]
    return train, test


def train_forecast_model(
    observations: pd.DataFrame,
    artifact_dir: str | Path,
    synthetic: bool = True,
    training_data_source: str = "synthetic",
    production_approved: bool = False,
) -> dict[str, Any]:
    observations = observations.copy()
    observations["attendance_date"] = (
        pd.to_datetime(
            observations["attendance_date"],
            utc=True,
        )
        .dt.tz_convert(None)
        .dt.normalize()
    )

    counts = observations.groupby("department").size()
    if len(observations) < MINIMUM_TOTAL_OBSERVATIONS:
        raise ValueError(
            "insufficient historical data: at least "
            f"{MINIMUM_TOTAL_OBSERVATIONS} department-date observations are required"
        )
    if counts.lt(MINIMUM_DEPARTMENT_OBSERVATIONS).any():
        raise ValueError(
            "insufficient historical data per department: at least "
            f"{MINIMUM_DEPARTMENT_OBSERVATIONS} observations per department"
        )

    featured = build_training_features(observations)
    if featured.empty:
        raise ValueError("insufficient feature rows for model training")

    train_featured, test_featured = chronological_split(featured)
    train_matrix = model_feature_frame(train_featured)
    test_matrix = model_feature_frame(test_featured)
    test_matrix = test_matrix.reindex(
        columns=train_matrix.columns,
        fill_value=0.0,
    )

    actual = test_featured[TARGET_NAME].to_numpy(dtype=float)
    baseline_predictions = test_featured["lag_1"].to_numpy(dtype=float)

    model = RandomForestRegressor(
        n_estimators=200,
        random_state=42,
        min_samples_leaf=2,
        n_jobs=-1,
    )
    model.fit(train_matrix, train_featured[TARGET_NAME])
    forest_predictions = model.predict(test_matrix)

    baseline_mae = mean_absolute_error(actual, baseline_predictions)
    forest_mae = mean_absolute_error(actual, forest_predictions)
    forest_rmse = root_mean_squared_error(actual, forest_predictions)
    forest_smape = symmetric_mean_absolute_percentage_error(
        actual,
        forest_predictions,
    )

    forest_meaningfully_better = forest_mae < baseline_mae * 0.95
    if forest_meaningfully_better:
        model_name = "RandomForestRegressor"
    else:
        model_name = "HistoricalBaseline"

    artifact_path = Path(artifact_dir)
    artifact_path.mkdir(parents=True, exist_ok=True)
    artifact_file = artifact_path / "model.joblib"

    joblib.dump(
        {
            "model_name": model_name,
            "forest_model": model,
            "feature_columns": list(train_matrix.columns),
            "target": TARGET_NAME,
        },
        artifact_file,
    )

    metadata = {
        "model_name": model_name,
        "model_version": "1",
        "training_timestamp": datetime.now(UTC).isoformat(),
        "historical_data_cutoff_date": (
            str(max(observations["attendance_date"]).date())
        ),
        "target_definition": "Observed department daily punch-in count",
        "feature_names": list(train_matrix.columns),
        "training_data_period": {
            "start": str(min(observations["attendance_date"]).date()),
            "end": str(max(observations["attendance_date"]).date()),
        },
        "evaluation": {
            "baseline_mae": baseline_mae,
            "baseline_rmse": root_mean_squared_error(
                actual,
                baseline_predictions,
            ),
            "baseline_smape": symmetric_mean_absolute_percentage_error(
                actual,
                baseline_predictions,
            ),
            "random_forest_mae": forest_mae,
            "random_forest_rmse": forest_rmse,
            "random_forest_smape": forest_smape,
        },
        "training_configuration": {
            "chronological_test_days": 14,
            "random_state": 42,
            "n_estimators": 200,
            "min_samples_leaf": 2,
        },
        "baseline_comparison": {
            "forest_meaningfully_better": forest_meaningfully_better,
        },
    }
    import hashlib

    artifact_checksum = hashlib.sha256(artifact_file.read_bytes()).hexdigest()
    metadata["training_data_source"] = training_data_source
    metadata["production_approved"] = production_approved
    metadata["artifact_checksum"] = artifact_checksum
    (artifact_path / "metadata.json").write_text(
        json.dumps(metadata, indent=2),
        encoding="utf-8",
    )
    return metadata
