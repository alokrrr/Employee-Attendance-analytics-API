"""Leakage-safe department forecast feature engineering."""

from __future__ import annotations

import pandas as pd

from app.ml.dataset import TARGET_NAME


def build_training_features(
    observations: pd.DataFrame,
) -> pd.DataFrame:
    frame = observations.copy()
    frame = frame.sort_values(
        ["department", "attendance_date"],
        kind="stable",
    )

    lagged = frame.groupby("department", sort=False)[TARGET_NAME].shift(1)
    frame["lag_1"] = lagged
    frame["rolling_7"] = frame.groupby(
        "department",
        sort=False,
    )["lag_1"].transform(lambda values: values.rolling(window=7, min_periods=1).mean())
    frame["rolling_14"] = frame.groupby(
        "department",
        sort=False,
    )["lag_1"].transform(lambda values: values.rolling(window=14, min_periods=1).mean())
    frame["rolling_30"] = frame.groupby(
        "department",
        sort=False,
    )["lag_1"].transform(lambda values: values.rolling(window=30, min_periods=1).mean())

    frame["day_of_week"] = frame["attendance_date"].dt.dayofweek
    frame["day_of_month"] = frame["attendance_date"].dt.day
    frame["month"] = frame["attendance_date"].dt.month
    frame["week_of_year"] = frame["attendance_date"].dt.isocalendar().week.astype(int)
    frame = frame.dropna(subset=["lag_1"]).reset_index(drop=True)
    return frame


def model_feature_frame(
    features: pd.DataFrame,
) -> pd.DataFrame:
    base = features[
        [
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
    ]
    return pd.get_dummies(
        base,
        columns=["department"],
        dtype=float,
    )
