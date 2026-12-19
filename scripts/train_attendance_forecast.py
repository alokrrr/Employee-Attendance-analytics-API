"""Offline training script for department attendance forecasting."""

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pymongo.errors import PyMongoError  # noqa: E402

from app.database.mongodb import get_database  # noqa: E402
from app.ml.dataset import build_observation_frame  # noqa: E402
from app.ml.preprocessing import validate_observation_frame  # noqa: E402
from app.ml.training import train_forecast_model  # noqa: E402
from app.repositories.analytics_repository import (  # noqa: E402
    AnalyticsRepository,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--artifact-dir",
        default=os.getenv(
            "ATTENDANCE_FORECAST_ARTIFACT_DIR",
            "artifacts/attendance_forecast",
        ),
    )
    args = parser.parse_args()

    try:
        observations = AnalyticsRepository(
            get_database()
        ).department_attendance_observations()
    except PyMongoError as exc:
        raise SystemExit(
            f"Training blocked: MongoDB unavailable ({type(exc).__name__})"
        ) from exc
    frame = validate_observation_frame(build_observation_frame(observations))
    metadata = train_forecast_model(
        frame,
        args.artifact_dir,
        synthetic=False,
        training_data_source="real_mongo",
        production_approved=False,
    )
    print(metadata["model_name"])
    print(metadata["evaluation"])


if __name__ == "__main__":
    main()
