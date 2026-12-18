"""Run the synthetic attendance forecasting demonstration."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ml.dataset import build_observation_frame  # noqa: E402
from app.ml.model_loader import load_forecast_artifact as load_local_forecast_artifact  # noqa: E402
from app.ml.prediction import forecast_department  # noqa: E402
from app.ml.training import train_forecast_model  # noqa: E402
from scripts.generate_synthetic_attendance import generate_synthetic_observations  # noqa: E402

DEMO_ARTIFACT_DIR = ROOT / "demo_artifacts" / "attendance_forecast"
DEMO_CHART = ROOT / "demo_data" / "synthetic_attendance" / "synthetic_forecast.png"


def main() -> None:
    frame, csv_path = generate_synthetic_observations()
    observations = build_observation_frame(
        frame.drop(columns=["synthetic"]).to_dict("records")
    )
    metadata = train_forecast_model(
        observations,
        DEMO_ARTIFACT_DIR,
        synthetic=True,
        training_data_source="synthetic",
        production_approved=False,
    )
    os.environ["ATTENDANCE_FORECAST_ARTIFACT_DIR"] = str(DEMO_ARTIFACT_DIR)
    artifact, loaded_metadata = load_local_forecast_artifact()

    print("SYNTHETIC_DEMONSTRATION=True")
    print(f"dataset={csv_path}")
    print(f"artifact_directory={DEMO_ARTIFACT_DIR}")
    print(f"model={loaded_metadata['model_name']}")
    print(f"baseline_mae={metadata['evaluation']['baseline_mae']:.4f}")
    print(f"baseline_rmse={metadata['evaluation']['baseline_rmse']:.4f}")
    print(f"random_forest_mae={metadata['evaluation']['random_forest_mae']:.4f}")
    print(f"random_forest_rmse={metadata['evaluation']['random_forest_rmse']:.4f}")

    plt.figure(figsize=(12, 7))
    for department in sorted(observations["department"].unique()):
        department_history = observations[
            observations["department"] == department
        ].sort_values("attendance_date")
        plt.plot(
            department_history["attendance_date"].tail(60),
            department_history["department_daily_punch_in_count"].tail(60),
            marker=".",
            label=f"{department} synthetic history",
        )
        forecast = forecast_department(
            department,
            7,
            department_history,
            artifact,
        )
        forecast_dates = pd.to_datetime([entry["date"] for entry in forecast])
        forecast_counts = [entry["predicted_count"] for entry in forecast]
        plt.plot(
            forecast_dates,
            forecast_counts,
            linestyle="--",
            marker="o",
            label=f"{department} synthetic forecast",
        )
        print(f"{department}_forecast={forecast}")

    plt.title("Synthetic Department Attendance: 60-day History and 7-day Forecast")
    plt.xlabel("Date")
    plt.ylabel("Synthetic department punch-in count")
    plt.xticks(rotation=45)
    plt.legend()
    plt.tight_layout()
    DEMO_CHART.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(DEMO_CHART)
    plt.close()
    print(f"synthetic_chart={DEMO_CHART}")


if __name__ == "__main__":
    main()
