"""MongoDB analytics aggregation execution."""

from typing import Any

from pymongo.database import Database


class AnalyticsRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def employee_monthly(
        self,
        pipeline: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        return next(self.database.employees.aggregate(pipeline), None)

    def department_summary(
        self,
        pipeline: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        return list(self.database.employees.aggregate(pipeline))

    def late_leaderboard(
        self,
        pipeline: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        return list(self.database.attendance_logs.aggregate(pipeline))

    def department_trend(
        self,
        pipeline: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        return list(self.database.aggregate(pipeline))

    def explain(self, operation: dict[str, Any]) -> dict[str, Any]:
        return self.database.command(
            {"explain": operation, "verbosity": "executionStats"}
        )
