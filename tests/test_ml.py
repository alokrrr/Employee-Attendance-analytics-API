from datetime import UTC, datetime, timedelta

import mongomock
import pytest
from fastapi.testclient import TestClient

from app import main
from app.api.dependencies import get_current_user
from app.database.mongodb import set_database
from app.ml.dataset import TARGET_NAME, build_observation_frame
from app.ml.features import build_training_features
from app.ml.model_loader import load_forecast_artifact
from app.ml.prediction import forecast_department
from app.ml.training import train_forecast_model


def synthetic_observations(departments=("Engineering", "Sales"), days=40):
    start = datetime(2026, 1, 1, tzinfo=UTC)
    rows = []
    for department_index, department in enumerate(departments):
        for offset in range(days):
            count = 10 + department_index * 3 + (offset % 7)
            rows.append(
                {
                    "department": department,
                    "attendance_date": (start + timedelta(days=offset)).isoformat(),
                    TARGET_NAME: count,
                }
            )
    return rows


def test_dataset_duplicate_handling_and_observed_dates():
    observations = [
        {
            "department": "Engineering",
            "attendance_date": "2026-01-01",
            TARGET_NAME: 2,
        },
        {
            "department": "Engineering",
            "attendance_date": "2026-01-01",
            TARGET_NAME: 3,
        },
        {
            "department": "Engineering",
            "attendance_date": "2026-01-03",
            TARGET_NAME: 1,
        },
    ]
    frame = build_observation_frame(observations)
    assert len(frame) == 2
    assert frame.iloc[0][TARGET_NAME] == 5
    assert frame.iloc[1][TARGET_NAME] == 1


def test_missing_and_invalid_observations_are_removed():
    frame = build_observation_frame(
        [
            {
                "department": None,
                "attendance_date": "2026-01-01",
                TARGET_NAME: 3,
            },
            {
                "department": "Engineering",
                "attendance_date": "not-a-date",
                TARGET_NAME: 2,
            },
            {
                "department": "Engineering",
                "attendance_date": "2026-01-01",
                TARGET_NAME: -1,
            },
        ]
    )
    assert frame.empty


def test_feature_lags_and_rolling_windows_do_not_use_current_target():
    rows = synthetic_observations(("Engineering",), days=10)
    frame = build_observation_frame(rows)
    featured = build_training_features(frame)
    first = featured.iloc[0]
    assert first["lag_1"] == 10
    assert first["rolling_7"] == 10
    assert first["rolling_14"] == 10
    assert first[TARGET_NAME] == 11


def test_department_features_remain_separated():
    frame = build_observation_frame(synthetic_observations(days=10))
    featured = build_training_features(frame)
    engineering = featured[featured["department"] == "Engineering"]
    sales = featured[featured["department"] == "Sales"]
    assert not engineering.empty
    assert not sales.empty
    assert engineering.iloc[0]["lag_1"] == 10
    assert sales.iloc[0]["lag_1"] == 13


def test_training_and_artifact_persistence(tmp_path):
    frame = build_observation_frame(synthetic_observations(days=40))
    metadata = train_forecast_model(frame, tmp_path)
    assert metadata["model_name"] in {
        "HistoricalBaseline",
        "RandomForestRegressor",
    }
    assert (tmp_path / "model.joblib").is_file()
    assert (tmp_path / "metadata.json").is_file()
    assert "baseline_mae" in metadata["evaluation"]
    assert "random_forest_mae" in metadata["evaluation"]


def test_training_insufficient_history(tmp_path):
    frame = build_observation_frame(synthetic_observations(days=10))
    with pytest.raises(ValueError, match="insufficient historical data"):
        train_forecast_model(frame, tmp_path)


def test_recursive_prediction_and_negative_prevention(tmp_path):
    frame = build_observation_frame(synthetic_observations(days=40))
    metadata = train_forecast_model(frame, tmp_path)
    artifact = {
        "model_name": "HistoricalBaseline",
        "forest_model": None,
        "feature_columns": [],
        "target": TARGET_NAME,
    }
    forecast = forecast_department(
        "Engineering",
        7,
        frame,
        artifact,
    )
    assert len(forecast) == 7
    assert all(item["predicted_count"] >= 0 for item in forecast)
    forecast_dates = [datetime.fromisoformat(item["date"]).date() for item in forecast]
    assert all(
        (forecast_dates[index] - forecast_dates[index - 1]).days == 1
        for index in range(1, len(forecast_dates))
    )
    assert metadata["model_name"] in {
        "HistoricalBaseline",
        "RandomForestRegressor",
    }


def test_missing_model_artifact(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "ATTENDANCE_FORECAST_ARTIFACT_DIR",
        str(tmp_path / "missing"),
    )
    with pytest.raises(FileNotFoundError):
        load_forecast_artifact()


@pytest.fixture
def ml_client():
    main.app.dependency_overrides[get_current_user] = lambda: {
        "username": "employee",
        "role": "EMPLOYEE",
        "emp_code": "EMP0001",
        "departments": [],
    }
    with TestClient(main.app) as client:
        yield client
    main.app.dependency_overrides.pop(get_current_user, None)


def test_employee_forecast_access_is_forbidden():
    main.app.dependency_overrides[get_current_user] = lambda: {
        "username": "employee",
        "role": "EMPLOYEE",
        "emp_code": "EMP0001",
        "departments": [],
    }
    fake = mongomock.MongoClient()
    main.db = fake.db
    set_database(fake.db)
    fake.db.employees.insert_one(
        {
            "emp_code": "EMP0001",
            "name": "Employee",
            "email": "employee@example.com",
            "department": "Engineering",
            "shift_start": "09:30",
            "shift_end": "18:30",
            "joined_on": "2026-01-01",
        }
    )
    with TestClient(main.app) as client:
        response = client.get(
            "/api/v1/ml/attendance-forecast?department=Engineering&horizon_days=7"
        )
    main.app.dependency_overrides.pop(get_current_user, None)
    assert response.status_code == 403


def test_forecast_horizon_is_limited_by_contract():
    main.app.dependency_overrides[get_current_user] = lambda: {
        "username": "hr",
        "role": "HR",
        "emp_code": None,
        "departments": [],
    }
    fake = mongomock.MongoClient()
    main.db = fake.db
    set_database(fake.db)
    with TestClient(main.app) as client:
        response = client.get(
            "/api/v1/ml/attendance-forecast?department=Engineering&horizon_days=15"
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
            "/api/v1/ml/attendance-forecast?department=Engineering&horizon_days=7"
        )
    main.app.dependency_overrides.pop(get_current_user, None)
    assert response.status_code == 403


def test_missing_artifact_returns_503(monkeypatch, tmp_path):
    fake = mongomock.MongoClient()
    main.db = fake.db
    set_database(fake.db)
    fake.db.employees.insert_one(
        {
            "emp_code": "EMP0003",
            "name": "Employee",
            "email": "employee@example.com",
            "department": "Engineering",
            "shift_start": "09:30",
            "shift_end": "18:30",
            "joined_on": "2026-01-01",
        }
    )
    fake.db.attendance_logs.insert_one(
        {
            "emp_code": "EMP0003",
            "date": "2026-01-01",
            "status": "PRESENT",
            "punch_in": datetime(2026, 1, 1, 4, 0, tzinfo=UTC),
            "punch_out": None,
        }
    )
    monkeypatch.setenv(
        "ATTENDANCE_FORECAST_ARTIFACT_DIR",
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
            "/api/v1/ml/attendance-forecast?department=Engineering&horizon_days=7"
        )
    main.app.dependency_overrides.pop(get_current_user, None)
    assert response.status_code == 503


def test_valid_forecast_endpoint_with_synthetic_artifact(monkeypatch, tmp_path):
    fake = mongomock.MongoClient()
    main.db = fake.db
    set_database(fake.db)
    fake.db.employees.insert_one(
        {
            "emp_code": "EMP0004",
            "name": "Employee",
            "email": "employee@example.com",
            "department": "Engineering",
            "shift_start": "09:30",
            "shift_end": "18:30",
            "joined_on": "2026-01-01",
        }
    )
    frame = build_observation_frame(
        synthetic_observations(("Engineering", "Sales"), days=40)
    )
    train_forecast_model(frame, tmp_path)
    monkeypatch.setenv(
        "ATTENDANCE_FORECAST_ARTIFACT_DIR",
        str(tmp_path),
    )

    from app.repositories.analytics_repository import AnalyticsRepository

    observations = synthetic_observations(("Engineering", "Sales"), days=40)
    monkeypatch.setattr(
        AnalyticsRepository,
        "department_attendance_observations",
        lambda self: observations,
    )
    main.app.dependency_overrides[get_current_user] = lambda: {
        "username": "hr",
        "role": "HR",
        "emp_code": None,
        "departments": [],
    }
    loaded_artifact = {
        "model_name": "HistoricalBaseline",
        "forest_model": None,
        "feature_columns": [],
        "target": "department_daily_punch_in_count",
    }
    loaded_metadata = {
        "model_name": "HistoricalBaseline",
        "model_version": "1",
        "training_data_source": "real_mongo",
        "production_approved": True,
        "historical_data_cutoff_date": "2026-02-09",
    }
    main.model_registry = type(
        "TestRegistry",
        (),
        {
            "get_model": lambda self, model_type: {
                "artifact": loaded_artifact,
                "metadata": loaded_metadata,
            }
        },
    )()
    with TestClient(main.app) as client:
        response = client.get(
            "/api/v1/ml/attendance-forecast?department=Engineering&horizon_days=7"
        )
    main.app.dependency_overrides.pop(get_current_user, None)
    assert response.status_code == 200
    payload = response.json()
    assert payload["department"] == "Engineering"
    assert payload["forecast_horizon_days"] == 7
    assert len(payload["forecast"]) == 7


def test_synthetic_generator_is_reproducible(tmp_path):
    from scripts.generate_synthetic_attendance import (
        generate_synthetic_observations,
    )

    first, first_csv = generate_synthetic_observations(
        seed=2026,
        output_dir=tmp_path / "first",
    )
    second, second_csv = generate_synthetic_observations(
        seed=2026,
        output_dir=tmp_path / "second",
    )
    assert first.equals(second)
    assert first_csv.read_bytes() == second_csv.read_bytes()
    assert set(first["department"]) == {"Engineering", "Sales", "HR"}
    assert len(first) == 365 * 3
    assert first["synthetic"].all()
    assert first["department_daily_punch_in_count"].ge(0).all()


def test_synthetic_generator_metadata_is_labelled(tmp_path):
    import json

    from scripts.generate_synthetic_attendance import (
        generate_synthetic_observations,
    )

    _, csv_path = generate_synthetic_observations(
        seed=2026,
        output_dir=tmp_path,
    )
    metadata_path = tmp_path / "synthetic_department_attendance_metadata.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    assert metadata["label"] == "SYNTHETIC"
    assert "Not real employee data" in metadata["description"]
    assert metadata["random_seed"] == 2026
    assert csv_path.exists()
