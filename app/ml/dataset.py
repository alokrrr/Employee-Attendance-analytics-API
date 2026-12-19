"""Department-date attendance dataset creation."""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd

TARGET_NAME = "department_daily_punch_in_count"


def build_observation_frame(
    observations: Iterable[dict],
) -> pd.DataFrame:
    frame = pd.DataFrame(
        list(observations),
        columns=["department", "attendance_date", TARGET_NAME],
    )
    if frame.empty:
        return frame

    frame["department"] = frame["department"].astype("string")
    frame["attendance_date"] = (
        pd.to_datetime(
            frame["attendance_date"],
            errors="coerce",
            utc=True,
        )
        .dt.tz_convert(None)
        .dt.normalize()
    )
    frame[TARGET_NAME] = pd.to_numeric(
        frame[TARGET_NAME],
        errors="coerce",
    )

    frame = frame.dropna(subset=["department", "attendance_date", TARGET_NAME])
    frame = frame.loc[frame[TARGET_NAME] >= 0]
    frame = frame.groupby(
        ["department", "attendance_date"],
        as_index=False,
        dropna=True,
    )[TARGET_NAME].sum()
    frame = frame.sort_values(
        ["department", "attendance_date"],
        kind="stable",
    ).reset_index(drop=True)
    return frame
