"""Shift-aware attendance anomaly feature engineering."""

from __future__ import annotations

from datetime import datetime

import pandas as pd

from app.ml.anomaly.rules import parse_hm


def punch_deviation_minutes(
    punched_at: datetime | str | None,
    shift_time: str | None,
) -> float | None:
    if punched_at is None or pd.isna(punched_at) or not shift_time:
        return None
    if not isinstance(punched_at, (datetime, str)):
        if pd.isna(punched_at):
            return None
        return None
    if isinstance(punched_at, str):
        try:
            normalized = (
                punched_at[:-1] + "+00:00" if punched_at.endswith("Z") else punched_at
            )
            punched_at = datetime.fromisoformat(normalized)
            punched_at = punched_at.replace(tzinfo=None)
        except ValueError:
            return None
    shift = parse_hm(shift_time)
    if shift is None:
        return None
    return float(
        int(
            (punched_at.hour * 60 + punched_at.minute + punched_at.second / 60)
            - (shift.hour * 60 + shift.minute)
        )
    )


def build_anomaly_features(frame: pd.DataFrame) -> pd.DataFrame:
    features = pd.DataFrame(index=frame.index)
    features["work_hours"] = pd.to_numeric(
        frame.get("work_hours"),
        errors="coerce",
    )
    features["late_minutes"] = pd.to_numeric(
        frame.get("late_minutes"),
        errors="coerce",
    ).fillna(0)
    features["overtime_minutes"] = pd.to_numeric(
        frame.get("overtime_minutes"),
        errors="coerce",
    ).fillna(0)
    features["missing_punch_in"] = frame.get("punch_in").isna().astype(float)
    features["missing_punch_out"] = frame.get("punch_out").isna().astype(float)
    features["punch_in_deviation_minutes"] = [
        punch_deviation_minutes(punch_in, shift_start)
        for punch_in, shift_start in zip(
            frame.get("punch_in"),
            frame.get("shift_start"),
            strict=False,
        )
    ]
    features["punch_out_deviation_minutes"] = [
        punch_deviation_minutes(punch_out, shift_end)
        for punch_out, shift_end in zip(
            frame.get("punch_out"),
            frame.get("shift_end"),
            strict=False,
        )
    ]
    features["invalid_timestamp_order"] = [
        float(punch_in is not None and punch_out is not None and punch_out <= punch_in)
        for punch_in, punch_out in zip(
            frame.get("punch_in"),
            frame.get("punch_out"),
            strict=False,
        )
    ]
    return features
