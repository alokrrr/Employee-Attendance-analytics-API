"""Validation helpers for ML attendance observations."""

from __future__ import annotations

import pandas as pd

from app.ml.dataset import TARGET_NAME


def validate_observation_frame(frame: pd.DataFrame) -> pd.DataFrame:
    required = {"department", "attendance_date", TARGET_NAME}
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(f"missing required forecast columns: {sorted(missing)}")
    if frame.empty:
        raise ValueError("no observed attendance records are available")

    validated = frame.copy()
    validated["attendance_date"] = (
        pd.to_datetime(
            validated["attendance_date"],
            utc=True,
        )
        .dt.tz_convert(None)
        .dt.normalize()
    )
    validated[TARGET_NAME] = pd.to_numeric(
        validated[TARGET_NAME],
        errors="coerce",
    )
    validated = validated.dropna(subset=["department", "attendance_date", TARGET_NAME])
    validated = validated.loc[validated[TARGET_NAME] >= 0].sort_values(
        ["department", "attendance_date"],
        kind="stable",
    )
    if validated.empty:
        raise ValueError("no valid observed attendance records are available")
    return validated.reset_index(drop=True)
