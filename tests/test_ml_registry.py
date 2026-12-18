import hashlib
import json
from pathlib import Path

import joblib
import mongomock
from fastapi.testclient import TestClient
from sklearn.ensemble import IsolationForest

from app import main
from app.api.dependencies import get_current_user
from app.database.mongodb import set_database
from app.ml.registry.model_registry import ModelRegistry


def write_forecast_artifact(directory: Path, approved=True, synthetic=False):
    directory.mkdir(parents=True)
    artifact = {
        "model_name": "HistoricalBaseline",
        "forest_model": None,
        "feature_columns": [
            "department",
            "day_of_week",
        ],
        "target": "department_daily_punch_in_count",
        "feature_names": [
            "department",
            "day_of_week",
        ],
    }
    model_file = directory / "model.joblib"
    joblib.dump(artifact, model_file)
    metadata = {
        "model_name": "HistoricalBaseline",
        "model_version": "1",
        "training_data_source": "synthetic" if synthetic else "real_mongo",
        "production_approved": approved,
        "feature_names": [
            "department",
            "day_of_week",
        ],
        "target": "department_daily_punch_in_count",
    }
    metadata["artifact_checksum"] = hashlib.sha256(model_file.read_bytes()).hexdigest()
    (directory / "metadata.json").write_text(
        json.dumps(metadata),
        encoding="utf-8",
    )


def test_missing_artifact_is_not_ready(tmp_path):
    registry = ModelRegistry(str(tmp_path))
    assert registry.get_model("attendance_forecast") is None
    status = registry.status()
    assert status["models"]["attendance_forecast"]["status"] == "NOT_READY"


def test_valid_production_forecast_loads_once(tmp_path):
    write_forecast_artifact(
        tmp_path / "attendance_forecast",
        approved=True,
        synthetic=False,
    )
    registry = ModelRegistry(str(tmp_path))
    first = registry.get_model("attendance_forecast")
    second = registry.get_model("attendance_forecast")
    assert first is not None
    assert second is first
    assert registry.status()["models"]["attendance_forecast"]["status"] == "READY"


def test_synthetic_forecast_artifact_is_rejected(tmp_path):
    write_forecast_artifact(
        tmp_path / "attendance_forecast",
        approved=True,
        synthetic=True,
    )
    registry = ModelRegistry(str(tmp_path))
    assert registry.get_model("attendance_forecast") is None
    assert registry.status()["models"]["attendance_forecast"]["status"] == "INVALID"


def test_unapproved_forecast_artifact_is_rejected(tmp_path):
    write_forecast_artifact(
        tmp_path / "attendance_forecast",
        approved=False,
        synthetic=False,
    )
    registry = ModelRegistry(str(tmp_path))
    assert registry.get_model("attendance_forecast") is None


def test_missing_metadata_is_rejected(tmp_path):
    directory = tmp_path / "attendance_anomaly"
    directory.mkdir()
    joblib.dump(
        {
            "model_name": "IsolationForest",
            "target": "attendance_anomaly",
            "feature_names": [],
        },
        directory / "model.joblib",
    )
    registry = ModelRegistry(str(tmp_path))
    assert registry.get_model("attendance_anomaly") is None


def test_checksum_mismatch_is_rejected(tmp_path):
    write_forecast_artifact(
        tmp_path / "attendance_forecast",
        approved=True,
        synthetic=False,
    )
    metadata_path = tmp_path / "attendance_forecast" / "metadata.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    metadata["artifact_checksum"] = "0" * 64
    metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
    registry = ModelRegistry(str(tmp_path))
    assert registry.get_model("attendance_forecast") is None


def test_incompatible_anomaly_feature_names_are_rejected(tmp_path):
    directory = tmp_path / "attendance_anomaly"
    directory.mkdir()
    model_file = directory / "model.joblib"
    artifact = {
        "model_name": "IsolationForest",
        "target": "attendance_anomaly",
        "feature_names": ["wrong_feature"],
        "pipeline": IsolationForest(),
    }
    joblib.dump(artifact, model_file)
    metadata = {
        "model_name": "IsolationForest",
        "model_version": "1",
        "training_data_source": "real_mongo",
        "production_approved": True,
        "feature_names": ["wrong_feature"],
        "target": "attendance_anomaly",
    }
    metadata["artifact_checksum"] = hashlib.sha256(model_file.read_bytes()).hexdigest()
    (directory / "metadata.json").write_text(
        json.dumps(metadata),
        encoding="utf-8",
    )
    registry = ModelRegistry(str(tmp_path))
    assert registry.get_model("attendance_anomaly") is None
    assert registry.status()["models"]["attendance_anomaly"]["status"] == "INCOMPATIBLE"


def test_ml_status_hr_only():
    fake = mongomock.MongoClient()
    main.db = fake.db
    set_database(fake.db)
    main.model_registry = ModelRegistry(str(Path("/nonexistent/ml")))
    main.app.dependency_overrides[get_current_user] = lambda: {
        "username": "employee",
        "role": "EMPLOYEE",
        "emp_code": "EMP0001",
        "departments": [],
    }
    with TestClient(main.app) as client:
        forbidden = client.get("/api/v1/ml/status")
    main.app.dependency_overrides[get_current_user] = lambda: {
        "username": "hr",
        "role": "HR",
        "emp_code": None,
        "departments": [],
    }
    with TestClient(main.app) as client:
        allowed = client.get("/api/v1/ml/status")
    main.app.dependency_overrides.pop(get_current_user, None)
    assert forbidden.status_code == 403
    assert allowed.status_code == 200
