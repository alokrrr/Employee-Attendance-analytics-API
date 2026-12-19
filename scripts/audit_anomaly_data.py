"""Audit attendance data before anomaly model training."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pymongo.errors import PyMongoError  # noqa: E402

from app.database.mongodb import get_database  # noqa: E402
from app.repositories.analytics_repository import AnalyticsRepository  # noqa: E402


def main() -> None:
    try:
        records = AnalyticsRepository(get_database()).attendance_records_with_employees(
            "1900-01-01",
            "2100-12-31",
            None,
            100000,
        )
    except PyMongoError as exc:
        print("ANOMALY_DATA_READY=NO")
        print("reason=MongoDB unavailable")
        print(f"blocked_by={type(exc).__name__}")
        return
    presence = sum(
        record.get("status") in {"PRESENT", "WFH", "ON_DUTY"} for record in records
    )
    missing_out = sum(
        record.get("status") in {"PRESENT", "WFH", "ON_DUTY"}
        and record.get("punch_in") is not None
        and record.get("punch_out") is None
        for record in records
    )
    print("ANOMALY_DATA_READY=" + ("YES" if len(records) >= 20 else "NO"))
    print(f"attendance_records={len(records)}")
    print(f"presence_records={presence}")
    print(f"missing_punch_out_records={missing_out}")
    print("real_training_evaluation=UNAVAILABLE_UNTIL_LABELS_OR_REAL_HISTORY")


if __name__ == "__main__":
    main()
