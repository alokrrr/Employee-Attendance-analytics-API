from datetime import UTC, datetime, timedelta

import mongomock
import pytest
from fastapi.testclient import TestClient

from app import main
from app.api.dependencies import get_current_user
from app.database.mongodb import set_database
from app.ml.anomaly.dataset import build_anomaly_frame
from app.ml.anomaly.features import build_anomaly_features
from app.ml.anomaly.model_loader import load_anomaly_artifact
from app.ml.anomaly.rules import rule_findings
from app.ml.anomaly.training import train_anomaly_model


def normal_frame():
    records = []
    for index in range(30):
        punch_in = datetime(2026, 1, 1, 9, 30, tzinfo=UTC) + timedelta(days=index)
        punch_out = punch_in + timedelta(hours=8)
        records.append(
            {
                "emp_code": f"EMP{index:04d}",
                "department": "Engineering",
                "date": punch_in.strftime("%Y-%m-%d"),
                "status": "PRESENT",
                "punch_in": punch_in,
                "punch_out": punch_out,
                "work_hours": 8.0,
                "late_minutes": 0,
                "overtime_minutes": 0,
                "half_day": False,
                "shift_start": "09:30",
                "shift_end": "18:30",
            }
        )
    return build_anomaly_frame(records)


def test_missing_punch_in_rule():
    finding = rule_findings(
        {
            "status": "PRESENT",
            "punch_in": None,
            "punch_out": None,
            "work_hours": None,
            "overtime_minutes": 0,
        }
    )
    assert any(item["category"] == "MISSING_PUNCH_IN" for item in finding)


def test_missing_punch_out_rule():
    finding = rule_findings(
        {
            "status": "PRESENT",
            "punch_in": datetime(2026, 1, 1, 9, 30, tzinfo=UTC),
            "punch_out": None,
            "work_hours": None,
            "overtime_minutes": 0,
        }
    )
    assert any(item["category"] == "MISSING_PUNCH_OUT" for item in finding)


def test_invalid_timestamp_and_negative_duration_rules():
    finding = rule_findings(
        {
            "status": "PRESENT",
            "punch_in": datetime(2026, 1, 1, 18, 0, tzinfo=UTC),
            "punch_out": datetime(2026, 1, 1, 9, 0, tzinfo=UTC),
            "work_hours": -1.0,
            "overtime_minutes": -10,
        }
    )
    categories = {item["category"] for item in finding}
    assert "INVALID_TIMESTAMP_ORDER" in categories
    assert "INVALID_WORK_DURATION" in categories
    assert "INVALID_OVERTIME" in categories


def test_overnight_work_duration_rules():
    finding = rule_findings(
        {
            "status": "PRESENT",
            "punch_in": datetime(2026, 1, 1, 22, 0, tzinfo=UTC),
            "punch_out": datetime(2026, 1, 2, 6, 0, tzinfo=UTC),
            "work_hours": 8.0,
            "overtime_minutes": 30,
        }
    )
    assert finding == []


def test_feature_engineering_excludes_personal_identifiers():
    frame = normal_frame()
    features = build_anomaly_features(frame)
    assert "emp_code" not in features.columns
    assert "department" not in features.columns
    assert "work_hours" in features.columns
    assert "late_minutes" in features.columns
    assert "missing_punch_in" in features.columns


def test_anomaly_model_training_and_loading(tmp_path, monkeypatch):
    frame = normal_frame()
    features = build_anomaly_features(frame)
    metadata = train_anomaly_model(
        features,
        tmp_path,
        contamination=0.05,
        synthetic=True,
    )
    assert (tmp_path / "model.joblib").is_file()
    assert (tmp_path / "metadata.json").is_file()
    monkeypatch.setenv(
        "ATTENDANCE_ANOMALY_SYNTHETIC_ARTIFACT_DIR",
        str(tmp_path),
    )
    artifact, loaded_metadata = load_anomaly_artifact(synthetic=True)
    assert artifact["model_name"] == "IsolationForest"
    assert loaded_metadata["model_name"] == "IsolationForest"
    assert metadata["dataset_source"] == "synthetic"


def test_missing_anomaly_artifact(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "ATTENDANCE_ANOMALY_ARTIFACT_DIR",
        str(tmp_path / "missing"),
    )
    with pytest.raises(FileNotFoundError):
        from app.ml.anomaly.model_loader import load_anomaly_artifact

        load_anomaly_artifact(synthetic=False)


def test_employee_anomaly_api_denied():
    fake = mongomock.MongoClient()
    main.db = fake.db
    set_database(fake.db)
    main.app.dependency_overrides[get_current_user] = lambda: {
        "username": "employee",
        "role": "EMPLOYEE",
        "emp_code": "EMP0001",
        "departments": [],
    }
    with TestClient(main.app) as client:
        response = client.get(
            "/api/v1/ml/attendance-anomalies"
            "?department=Engineering"
            "&start_date=2026-01-01"
            "&end_date=2026-01-31"
        )
    main.app.dependency_overrides.pop(get_current_user, None)
    assert response.status_code == 403


def test_invalid_anomaly_date_range(monkeypatch):
    fake = mongomock.MongoClient()
    main.db = fake.db
    set_database(fake.db)
    main.app.dependency_overrides[get_current_user] = lambda: {
        "username": "hr",
        "role": "HR",
        "emp_code": None,
        "departments": [],
    }
    with TestClient(main.app) as client:
        response = client.get(
            "/api/v1/ml/attendance-anomalies?start_date=2026-02-01&end_date=2026-01-31"
        )
    main.app.dependency_overrides.pop(get_current_user, None)
    assert response.status_code == 422


def test_manager_cannot_request_another_department(monkeypatch):
    fake = mongomock.MongoClient()
    main.db = fake.db
    set_database(fake.db)
    fake.db.employees.insert_one(
        {
            "emp_code": "EMP0002",
            "name": "Manager",
            "email": "manager@example.com",
            "department": "Sales",
            "shift_start": "09:30",
            "shift_end": "18:30",
            "joined_on": "2026-01-01",
        }
    )
    main.app.dependency_overrides[get_current_user] = lambda: {
        "username": "manager",
        "role": "MANAGER",
        "emp_code": None,
        "departments": ["Sales"],
    }
    with TestClient(main.app) as client:
        response = client.get(
            "/api/v1/ml/attendance-anomalies"
            "?department=Engineering"
            "&start_date=2026-01-01"
            "&end_date=2026-01-31"
        )
    main.app.dependency_overrides.pop(get_current_user, None)
    assert response.status_code == 403


def test_missing_anomaly_artifact_api(monkeypatch, tmp_path):
    fake = mongomock.MongoClient()
    main.db = fake.db
    set_database(fake.db)
    monkeypatch.setenv(
        "ATTENDANCE_ANOMALY_ARTIFACT_DIR",
        str(tmp_path / "missing"),
    )
    main.app.dependency_overrides[get_current_user] = lambda: {
        "username": "hr",
        "role": "HR",
        "emp_code": None,
        "departments": [],
    }
    main.model_registry = type(
        "MissingRegistry",
        (),
        {"get_model": lambda self, model_type: None},
    )()
    with TestClient(main.app) as client:
        response = client.get(
            "/api/v1/ml/attendance-anomalies"
            "?department=Engineering"
            "&start_date=2026-01-01"
            "&end_date=2026-01-31"
        )
    main.app.dependency_overrides.pop(get_current_user, None)
    assert response.status_code == 200
    assert response.json()["ml_model_available"] is False


def test_valid_synthetic_anomaly_api(monkeypatch, tmp_path):
    fake = mongomock.MongoClient()
    main.db = fake.db
    set_database(fake.db)
    fake.db.employees.insert_one(
        {
            "emp_code": "EMP0005",
            "name": "Employee",
            "email": "employee@example.com",
            "department": "Engineering",
            "shift_start": "09:30",
            "shift_end": "18:30",
            "joined_on": "2026-01-01",
        }
    )
    frame = normal_frame()
    features = build_anomaly_features(frame)
    train_anomaly_model(
        features,
        tmp_path,
        contamination=0.05,
        synthetic=True,
    )
    monkeypatch.setenv(
        "ATTENDANCE_ANOMALY_ARTIFACT_DIR",
        str(tmp_path),
    )

    from app.repositories.analytics_repository import AnalyticsRepository

    monkeypatch.setattr(
        AnalyticsRepository,
        "attendance_records_with_employees",
        lambda self, start, end, department, limit: frame.to_dict("records"),
    )
    main.app.dependency_overrides[get_current_user] = lambda: {
        "username": "hr",
        "role": "HR",
        "emp_code": None,
        "departments": [],
    }
    import json

    import joblib

    artifact = joblib.load(tmp_path / "model.joblib")
    metadata = json.loads((tmp_path / "metadata.json").read_text(encoding="utf-8"))
    metadata["dataset_source"] = "real_mongo"
    metadata["production_approved"] = True
    main.model_registry = type(
        "TestAnomalyRegistry",
        (),
        {
            "get_model": lambda self, model_type: {
                "artifact": artifact,
                "metadata": metadata,
            }
        },
    )()
    with TestClient(main.app) as client:
        response = client.get(
            "/api/v1/ml/attendance-anomalies"
            "?department=Engineering"
            "&start_date=2026-01-01"
            "&end_date=2026-01-31"
            "&limit=50"
        )
    main.app.dependency_overrides.pop(get_current_user, None)
    assert response.status_code == 200
    payload = response.json()
    assert payload["department"] == "Engineering"
    assert "items" in payload
    assert payload["ml_model_available"] is True


def test_synthetic_generator_is_reproducible_and_labelled(tmp_path):
    from scripts.generate_synthetic_anomalies import (
        generate_synthetic_anomalies,
    )

    first, first_csv = generate_synthetic_anomalies(
        seed=2026,
        output_dir=tmp_path / "one",
    )
    second, second_csv = generate_synthetic_anomalies(
        seed=2026,
        output_dir=tmp_path / "two",
    )
    assert first.equals(second)
    assert first_csv.read_bytes() == second_csv.read_bytes()
    assert first["synthetic"].all()
    assert set(first["department"]) == {"Engineering", "Sales", "HR"}
    assert "ground_truth_anomaly" in first.columns


def test_synthetic_classification_metrics():
    from app.ml.anomaly.evaluation import classification_metrics

    metrics = classification_metrics(
        [0, 0, 1, 1, 1],
        [0, 1, 1, 0, 1],
    )
    assert metrics["true_positive"] == 2
    assert metrics["false_positive"] == 1
    assert metrics["false_negative"] == 1
    assert metrics["true_negative"] == 1
    assert 0.0 <= metrics["precision"] <= 1.0
