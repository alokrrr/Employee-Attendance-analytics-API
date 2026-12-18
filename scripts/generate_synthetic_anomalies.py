"""Generate labelled synthetic attendance records for anomaly demonstrations."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

OUTPUT_DIR = ROOT / "demo_data" / "synthetic_anomalies"
SEED = 2026


def generate_synthetic_anomalies(
    seed: int = SEED,
    output_dir: Path = OUTPUT_DIR,
) -> tuple[pd.DataFrame, Path]:
    rng = np.random.default_rng(seed)
    departments = {
        "Engineering": ("09:30", "18:30"),
        "Sales": ("09:30", "18:30"),
        "HR": ("10:00", "19:00"),
    }
    rows = []
    start = datetime(2026, 1, 1, tzinfo=UTC)

    for department_index, (department, (shift_start, shift_end)) in enumerate(
        departments.items()
    ):
        for record_index in range(180):
            date = start + timedelta(days=int(record_index * 1.7) % 365)
            shift_hour, shift_minute = map(int, shift_start.split(":"))
            punch_in = date.replace(
                hour=shift_hour,
                minute=shift_minute,
            ) + timedelta(minutes=int(rng.normal(0, 12)))
            work_hours = max(
                0.0,
                float(rng.normal(8.5 - department_index * 0.2, 0.7)),
            )
            punch_out = punch_in + timedelta(seconds=int(work_hours * 3600))
            overtime = max(
                0,
                int(round(work_hours * 60 - 540)),
            )
            ground_truth = 0
            if record_index % 37 == 0:
                work_hours = float(rng.uniform(16.5, 20.0))
                punch_out = punch_in + timedelta(seconds=int(work_hours * 3600))
                overtime = int(work_hours * 60 - 540)
                ground_truth = 1
            elif record_index % 53 == 0:
                punch_out = None
                work_hours = None
                overtime = 0
                ground_truth = 1
            elif record_index % 71 == 0:
                punch_in = None
                ground_truth = 1

            late = 0
            if punch_in is not None:
                elapsed = (
                    punch_in.hour * 60
                    + punch_in.minute
                    - (shift_hour * 60 + shift_minute)
                )
                if elapsed > 10:
                    late = elapsed

            rows.append(
                {
                    "emp_code": f"EMP{department_index * 1000 + record_index + 1:04d}",
                    "department": department,
                    "date": date.strftime("%Y-%m-%d"),
                    "status": "PRESENT",
                    "punch_in": (
                        punch_in.isoformat() if punch_in is not None else None
                    ),
                    "punch_out": (
                        punch_out.isoformat() if punch_out is not None else None
                    ),
                    "work_hours": work_hours,
                    "late_minutes": late,
                    "overtime_minutes": overtime,
                    "half_day": bool(work_hours is not None and work_hours < 4.5),
                    "shift_start": shift_start,
                    "shift_end": shift_end,
                    "synthetic": True,
                    "ground_truth_anomaly": ground_truth,
                }
            )

    frame = pd.DataFrame(rows).sort_values(
        ["department", "date", "emp_code"],
        kind="stable",
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "synthetic_attendance_anomalies.csv"
    json_path = output_dir / "synthetic_attendance_anomalies_metadata.json"
    frame.to_csv(csv_path, index=False)
    metadata = {
        "label": "SYNTHETIC",
        "description": (
            "Synthetic labelled attendance records for anomaly detection "
            "demonstration only."
        ),
        "random_seed": seed,
        "ground_truth_field": "ground_truth_anomaly",
        "departments": list(departments),
        "record_count": len(frame),
    }
    json_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return frame, csv_path


def main() -> None:
    frame, csv_path = generate_synthetic_anomalies()
    print("SYNTHETIC_ANOMALY_DATA=True")
    print(f"rows={len(frame)}")
    print(f"synthetic_anomalies={int(frame['ground_truth_anomaly'].sum())}")
    print(f"dataset={csv_path}")


if __name__ == "__main__":
    main()
