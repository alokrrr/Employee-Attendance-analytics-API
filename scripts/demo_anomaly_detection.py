"""Synthetic anomaly detection demonstration."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ml.anomaly.dataset import build_anomaly_frame  # noqa: E402
from app.ml.anomaly.evaluation import classification_metrics  # noqa: E402
from app.ml.anomaly.features import build_anomaly_features  # noqa: E402
from app.ml.anomaly.model_loader import load_anomaly_artifact  # noqa: E402
from app.ml.anomaly.prediction import predict_attendance_anomalies  # noqa: E402
from app.ml.anomaly.training import train_anomaly_model  # noqa: E402
from scripts.generate_synthetic_anomalies import generate_synthetic_anomalies  # noqa: E402

ARTIFACT_DIR = ROOT / "demo_artifacts" / "attendance_anomaly"
CHART_DIR = ROOT / "demo_data" / "synthetic_anomalies"


def main() -> None:
    frame, csv_path = generate_synthetic_anomalies()
    anomaly_frame = build_anomaly_frame(frame.to_dict("records"))
    features = build_anomaly_features(anomaly_frame)
    train_anomaly_model(
        features,
        ARTIFACT_DIR,
        contamination=0.05,
        synthetic=True,
        training_start=str(anomaly_frame["date"].min()),
        training_end=str(anomaly_frame["date"].max()),
    )

    os.environ["ATTENDANCE_ANOMALY_SYNTHETIC_ARTIFACT_DIR"] = str(ARTIFACT_DIR)
    artifact, metadata = load_anomaly_artifact(synthetic=True)
    pipeline = artifact["pipeline"]
    feature_names = artifact["feature_names"]
    matrix = features.reindex(columns=feature_names, fill_value=0.0)
    predictions = pipeline.predict(matrix)
    predicted_binary = [1 if value == -1 else 0 for value in predictions]
    ground_truth = frame["ground_truth_anomaly"].tolist()
    metrics = classification_metrics(ground_truth, predicted_binary)
    findings = predict_attendance_anomalies(anomaly_frame, artifact)

    CHART_DIR.mkdir(parents=True, exist_ok=True)
    scores = pipeline.decision_function(matrix)
    plt.figure(figsize=(10, 5))
    plt.hist(scores, bins=30)
    plt.axvline(0, color="red", linestyle="--")
    plt.title("Synthetic Attendance Anomaly Scores")
    plt.xlabel("Isolation Forest decision function score")
    plt.ylabel("Synthetic record count")
    plt.tight_layout()
    chart_path = CHART_DIR / "synthetic_anomaly_scores.png"
    plt.savefig(chart_path)
    plt.close()

    work_hours = pd.to_numeric(
        frame["work_hours"],
        errors="coerce",
    )
    overtime = pd.to_numeric(
        frame["overtime_minutes"],
        errors="coerce",
    ).fillna(0)
    plt.figure(figsize=(9, 5))
    normal = pd.Series(predicted_binary) == 0
    plt.scatter(
        work_hours[normal],
        overtime[normal],
        alpha=0.5,
        label="Normal prediction",
    )
    plt.scatter(
        work_hours[~normal],
        overtime[~normal],
        color="red",
        alpha=0.8,
        label="Flagged prediction",
    )
    plt.title("Synthetic Normal versus Flagged Attendance Records")
    plt.xlabel("Synthetic work hours")
    plt.ylabel("Synthetic overtime minutes")
    plt.legend()
    plt.tight_layout()
    comparison_chart = CHART_DIR / "synthetic_normal_vs_flagged.png"
    plt.savefig(comparison_chart)
    plt.close()

    department_counts = (
        pd.DataFrame(
            {
                "department": frame["department"],
                "flagged": predicted_binary,
            }
        )
        .groupby("department")["flagged"]
        .sum()
    )
    plt.figure(figsize=(8, 5))
    department_counts.plot(kind="bar", color="darkorange")
    plt.title("Synthetic Department Anomaly Counts")
    plt.xlabel("Department")
    plt.ylabel("Flagged record count")
    plt.tight_layout()
    department_chart = CHART_DIR / "synthetic_department_anomaly_counts.png"
    plt.savefig(department_chart)
    plt.close()

    print("SYNTHETIC_ANOMALY_DEMONSTRATION=True")
    print(f"dataset={csv_path}")
    print(f"artifact_directory={ARTIFACT_DIR}")
    print(f"model={metadata['model_name']}")
    print(f"synthetic_precision={metrics['precision']:.4f}")
    print(f"synthetic_recall={metrics['recall']:.4f}")
    print(f"synthetic_f1={metrics['f1']:.4f}")
    print(f"flagged_records={len(findings)}")
    print(f"synthetic_chart={chart_path}")
    print(f"synthetic_comparison_chart={comparison_chart}")
    print(f"synthetic_department_chart={department_chart}")


if __name__ == "__main__":
    main()
