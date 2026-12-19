"""Train Isolation Forest on synthetic attendance anomaly records."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ml.anomaly.dataset import build_anomaly_frame  # noqa: E402
from app.ml.anomaly.features import build_anomaly_features  # noqa: E402
from app.ml.anomaly.training import train_anomaly_model  # noqa: E402

DEFAULT_ARTIFACT_DIR = ROOT / "demo_artifacts" / "attendance_anomaly"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--input",
        default=ROOT
        / "demo_data"
        / "synthetic_anomalies"
        / "synthetic_attendance_anomalies.csv",
    )
    parser.add_argument(
        "--artifact-dir",
        default=DEFAULT_ARTIFACT_DIR,
    )
    parser.add_argument("--contamination", type=float, default=0.05)
    args = parser.parse_args()

    frame = pd.read_csv(args.input)
    anomaly_frame = build_anomaly_frame(frame.to_dict("records"))
    features = build_anomaly_features(anomaly_frame)
    metadata = train_anomaly_model(
        features,
        args.artifact_dir,
        contamination=args.contamination,
        synthetic=True,
        training_start=str(anomaly_frame["date"].min()),
        training_end=str(anomaly_frame["date"].max()),
    )
    print("SYNTHETIC_ANOMALY_TRAINING=True")
    print(f"model={metadata['model_name']}")
    print(f"artifact_directory={args.artifact_dir}")
    print(metadata["evaluation"])


if __name__ == "__main__":
    main()
