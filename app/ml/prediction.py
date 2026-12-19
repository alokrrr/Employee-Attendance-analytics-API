"""Recursive department attendance forecasts."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pandas as pd

from app.ml.dataset import TARGET_NAME
from app.ml.features import model_feature_frame


def forecast_department(
    department: str,
    horizon_days: int,
    history: pd.DataFrame,
    artifact: dict[str, Any],
) -> list[dict]:
    if horizon_days < 1 or horizon_days > 14:
        raise ValueError("horizon_days must be between 1 and 14")
    department_history = history[history["department"].astype(str) == department].copy()
    if department_history.empty:
        raise ValueError("no historical observations are available for department")
    department_history = department_history.sort_values(
        "attendance_date",
        kind="stable",
    )
    department_history = department_history[
        ["department", "attendance_date", TARGET_NAME]
    ]

    model_name = artifact["model_name"]
    forest_model = artifact.get("forest_model")
    feature_columns = artifact["feature_columns"]
    if model_name == "RandomForestRegressor" and forest_model is None:
        raise ValueError("RandomForest model artifact is incomplete")

    result = []
    for _ in range(horizon_days):
        forecast_date = department_history["attendance_date"].max() + timedelta(days=1)
        lag_1 = float(department_history[TARGET_NAME].iloc[-1])
        recent = department_history[TARGET_NAME]
        rolling_7 = float(recent.shift(1).tail(7).mean()) if len(recent) else lag_1
        rolling_14 = float(recent.shift(1).tail(14).mean()) if len(recent) else lag_1
        rolling_30 = float(recent.shift(1).tail(30).mean()) if len(recent) else lag_1

        feature_row = pd.DataFrame(
            [
                {
                    "department": department,
                    "day_of_week": forecast_date.dayofweek,
                    "day_of_month": forecast_date.day,
                    "month": forecast_date.month,
                    "week_of_year": forecast_date.isocalendar().week,
                    "lag_1": lag_1,
                    "rolling_7": rolling_7,
                    "rolling_14": rolling_14,
                    "rolling_30": rolling_30,
                }
            ]
        )
        matrix = model_feature_frame(feature_row).reindex(
            columns=feature_columns,
            fill_value=0.0,
        )

        if model_name == "RandomForestRegressor":
            predicted = float(forest_model.predict(matrix)[0])
        else:
            predicted = lag_1
        predicted = max(0.0, predicted)

        result.append(
            {
                "date": forecast_date.strftime("%Y-%m-%d"),
                "predicted_count": round(predicted),
            }
        )
        department_history = pd.concat(
            [
                department_history,
                pd.DataFrame(
                    [
                        {
                            "department": department,
                            "attendance_date": forecast_date,
                            TARGET_NAME: predicted,
                        }
                    ]
                ),
            ],
            ignore_index=True,
        )
    return result
