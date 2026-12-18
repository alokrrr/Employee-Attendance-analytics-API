"""Generate reproducible synthetic department attendance observations."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ml.dataset import TARGET_NAME  # noqa: E402

SEED = 2026
DEPARTMENTS = {
    "Engineering": 55,
    "Sales": 42,
    "HR": 18,
}
OUTPUT_DIR = ROOT / "demo_data" / "synthetic_attendance"


def generate_synthetic_observations(
    seed: int = SEED,
    output_dir: Path = OUTPUT_DIR,
) -> tuple[pd.DataFrame, Path]:
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2025-01-01", "2025-12-31", freq="D")
    rows = []

    for department, base_count in DEPARTMENTS.items():
        department_phase = sum(ord(character) for character in department)
        for index, date in enumerate(dates):
            is_weekend = date.dayofweek >= 5
            weekday_factor = 0.42 if is_weekend else 1.0
            seasonal_factor = 1.0 + 0.08 * np.sin(
                (2 * np.pi * index / 365) + department_phase
            )
            trend_factor = 1.0 + index * 0.00018
            fluctuation = rng.normal(0.0, 1.8)

            count = base_count * weekday_factor * seasonal_factor * trend_factor
            count += fluctuation

            if is_weekend and rng.random() < 0.12:
                count *= rng.uniform(0.55, 0.82)
            if rng.random() < 0.025:
                count -= rng.uniform(8.0, 15.0)

            rows.append(
                {
                    "department": department,
                    "attendance_date": date.strftime("%Y-%m-%d"),
                    TARGET_NAME: int(max(0, round(count))),
                    "synthetic": True,
                }
            )

    frame = pd.DataFrame(rows)
    frame = frame.sort_values(
        ["department", "attendance_date"],
        kind="stable",
    )
    output_dir.mkdir(parents=True, exist_ok=True)

    csv_path = output_dir / "synthetic_department_attendance_365d.csv"
    json_path = output_dir / "synthetic_department_attendance_metadata.json"
    frame.to_csv(csv_path, index=False)
    metadata = {
        "label": "SYNTHETIC",
        "description": (
            "Reproducible synthetic department-level attendance counts. "
            "Not real employee data."
        ),
        "random_seed": seed,
        "departments": list(DEPARTMENTS),
        "start_date": "2025-01-01",
        "end_date": "2025-12-31",
        "target": TARGET_NAME,
    }
    json_path.write_text(
        json.dumps(metadata, indent=2),
        encoding="utf-8",
    )
    return frame, csv_path


def main() -> None:
    frame, csv_path = generate_synthetic_observations()
    print("SYNTHETIC_DATA=True")
    print(f"rows={len(frame)}")
    print(f"departments={sorted(frame['department'].unique())}")
    print(f"dataset={csv_path}")
    print(f"seed={SEED}")


if __name__ == "__main__":
    main()
