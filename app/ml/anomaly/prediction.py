"""Combine rule findings with Isolation Forest predictions."""

from __future__ import annotations

from typing import Any

import pandas as pd

from app.ml.anomaly.features import build_anomaly_features
from app.ml.anomaly.rules import rule_findings


def predict_attendance_anomalies(
    frame: pd.DataFrame,
    artifact: dict[str, Any],
) -> list[dict[str, Any]]:
    pipeline = artifact["pipeline"]
    feature_names = artifact["feature_names"]
    features = build_anomaly_features(frame)
    features = features.reindex(columns=feature_names, fill_value=0.0)
    ml_predictions = pipeline.predict(features)
    scores = pipeline.decision_function(features)

    findings = []
    for position, (_, row) in enumerate(frame.iterrows()):
        record = row.to_dict()
        rules = rule_findings(record)
        ml_anomaly = bool(ml_predictions[position] == -1)
        if not rules and not ml_anomaly:
            continue
        methods = []
        if rules:
            methods.append("RULE_BASED")
        if ml_anomaly:
            methods.append("ISOLATION_FOREST")
        first_rule = rules[0] if rules else None
        category = (
            first_rule["category"] if first_rule else "UNUSUAL_MULTIVARIATE_PATTERN"
        )
        explanation = (
            first_rule["explanation"]
            if first_rule
            else (
                "The record differs from the learned attendance pattern "
                "and requires review."
            )
        )
        findings.append(
            {
                "anomaly_detected": True,
                "attendance_reference": (
                    f"{record.get('emp_code')}@{record.get('date')}"
                ),
                "category": category,
                "detection_method": methods,
                "anomaly_score": round(float(scores[position]), 6),
                "triggered_rules": rules,
                "severity": "REVIEW_REQUIRED",
                "explanation": explanation,
                "recommended_action": (
                    "Review the underlying attendance record and approved "
                    "schedule or overtime context."
                ),
            }
        )
    return findings
