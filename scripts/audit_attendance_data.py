"""Audit attendance history before machine-learning training."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pymongo.errors import PyMongoError  # noqa: E402

from app.database.mongodb import get_database  # noqa: E402
from app.ml.dataset import build_observation_frame  # noqa: E402
from app.repositories.analytics_repository import AnalyticsRepository  # noqa: E402


def main() -> None:
    try:
        observations = AnalyticsRepository(
            get_database()
        ).department_attendance_observations()
    except PyMongoError as exc:
        print("DATA_READY=NO")
        print("reason=MongoDB unavailable")
        print(f"blocked_by={type(exc).__name__}")
        return
    frame = build_observation_frame(observations)
    if frame.empty:
        print("DATA_READY=NO")
        print("reason=no observed department-date punch-in records")
        return
    department_counts = frame.groupby("department").size()
    date_count = frame["attendance_date"].nunique()
    print(
        "DATA_READY="
        + ("YES" if len(frame) >= 60 and (department_counts >= 30).all() else "NO")
    )
    print(f"department_date_observations={len(frame)}")
    print(f"distinct_departments={frame['department'].nunique()}")
    print(f"distinct_dates={date_count}")
    print(
        "date_range="
        f"{frame['attendance_date'].min().date()} "
        f"to {frame['attendance_date'].max().date()}"
    )


if __name__ == "__main__":
    main()
