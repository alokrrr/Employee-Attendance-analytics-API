"""Read-only audit for real-data readiness of ML production models."""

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
        database = get_database()
        database.command("ping")
    except PyMongoError as exc:
        print("FORECAST_READY=NO")
        print("ANOMALY_READY=NO")
        print(f"reason=MongoDB unavailable ({type(exc).__name__})")
        return

    analytics = AnalyticsRepository(database)
    forecast_records = analytics.department_attendance_observations()
    anomaly_records = analytics.attendance_records_with_employees(
        "1900-01-01",
        "2100-12-31",
        None,
        100000,
    )

    departments = {
        record.get("department")
        for record in anomaly_records
        if record.get("department")
    }
    missing_punch_in = sum(
        record.get("punch_in") is None
        and record.get("status") in {"PRESENT", "WFH", "ON_DUTY"}
        for record in anomaly_records
    )
    missing_punch_out = sum(
        record.get("punch_out") is None
        and record.get("status") in {"PRESENT", "WFH", "ON_DUTY"}
        for record in anomaly_records
    )
    available_statuses = {
        record.get("status") for record in anomaly_records if record.get("status")
    }

    forecast_ready = (
        len(forecast_records) >= 60
        and len({record["department"] for record in forecast_records}) >= 1
    )
    print("FORECAST_READY=" + ("YES" if forecast_ready else "NO"))
    print(f"department_date_observations={len(forecast_records)}")
    forecast_departments = {record["department"] for record in forecast_records}
    print(f"forecast_departments={len(forecast_departments)}")
    print(f"attendance_records={len(anomaly_records)}")
    print(f"departments={len(departments)}")
    print(f"missing_punch_in={missing_punch_in}")
    print(f"missing_punch_out={missing_punch_out}")
    print(f"status_values={sorted(available_statuses)}")
    print("ANOMALY_READY=" + ("YES" if len(anomaly_records) >= 20 else "NO"))
    print("real_model_metrics=NOT_AVAILABLE_WITHOUT_REAL_LABELLED_TRAINING")


if __name__ == "__main__":
    main()
