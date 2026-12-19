"""Attendance-record dataset assembly for anomaly detection."""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd


def build_anomaly_frame(records: Iterable[dict]) -> pd.DataFrame:
    frame = pd.DataFrame(
        list(records),
        columns=[
            "emp_code",
            "department",
            "date",
            "status",
            "punch_in",
            "punch_out",
            "work_hours",
            "late_minutes",
            "overtime_minutes",
            "half_day",
            "shift_start",
            "shift_end",
        ],
    )
    if frame.empty:
        return frame
    frame["attendance_date"] = (
        pd.to_datetime(
            frame["date"],
            errors="coerce",
            utc=True,
        )
        .dt.tz_convert(None)
        .dt.normalize()
    )
    for column in (
        "work_hours",
        "late_minutes",
        "overtime_minutes",
    ):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame["half_day"] = frame["half_day"].fillna(False).astype(bool)
    for column in ("punch_in", "punch_out"):
        frame[column] = pd.to_datetime(
            frame[column],
            errors="coerce",
            utc=True,
        ).dt.tz_convert(None)
    return frame
