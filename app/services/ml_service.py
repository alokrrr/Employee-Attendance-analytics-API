"""Department attendance forecast service."""

from __future__ import annotations

from fastapi import HTTPException
from pymongo.database import Database

from app.ml.dataset import TARGET_NAME, build_observation_frame
from app.ml.prediction import forecast_department
from app.ml.preprocessing import validate_observation_frame
from app.repositories.analytics_repository import AnalyticsRepository
from app.repositories.employee_repository import EmployeeRepository


class AttendanceForecastService:
    def __init__(self, database: Database, registry=None) -> None:
        self.analytics = AnalyticsRepository(database)
        self.employees = EmployeeRepository(database)
        self.registry = registry

    def forecast(
        self,
        department: str,
        horizon_days: int,
        user: dict,
    ) -> dict:
        if horizon_days < 1 or horizon_days > 14:
            raise HTTPException(
                422,
                "horizon_days must be between 1 and 14",
            )
        if user["role"] == "EMPLOYEE":
            raise HTTPException(
                403,
                "department forecasts are not available to employees",
            )
        if user["role"] == "MANAGER" and department not in user.get("departments", []):
            raise HTTPException(
                403,
                "department is outside manager authorization",
            )
        if user["role"] not in {"MANAGER", "HR", "ADMIN"}:
            raise HTTPException(403, "insufficient permissions")
        if not self.employees.find_department(department):
            raise HTTPException(404, "department not found")

        if self.registry is None:
            raise HTTPException(
                503,
                "attendance forecast model registry is unavailable",
            )
        loaded = self.registry.get_model("attendance_forecast")
        if loaded is None:
            raise HTTPException(
                503,
                "approved production attendance forecast model is not ready",
            )
        artifact = loaded["artifact"]
        metadata = loaded["metadata"]

        observations = build_observation_frame(
            self.analytics.department_attendance_observations()
        )
        try:
            observations = validate_observation_frame(observations)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

        department_history = observations[
            observations["department"].astype(str) == department
        ]
        if department_history.empty:
            raise HTTPException(
                422,
                "no observed attendance history is available for department",
            )

        if metadata.get("model_name") not in {
            "RandomForestRegressor",
            "HistoricalBaseline",
        }:
            raise HTTPException(
                503,
                "attendance forecast model artifact is not approved",
            )
        forecast = forecast_department(
            department,
            horizon_days,
            department_history,
            artifact,
        )
        return {
            "department": department,
            "target": TARGET_NAME,
            "forecast_horizon_days": horizon_days,
            "model_name": metadata["model_name"],
            "data_cutoff_date": metadata["historical_data_cutoff_date"],
            "forecast": forecast,
        }
