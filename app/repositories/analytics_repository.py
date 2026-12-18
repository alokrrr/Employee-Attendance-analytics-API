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

    def department_attendance_observations(
        self,
    ) -> list[dict[str, Any]]:
        pipeline = [
            {
                "$match": {
                    "punch_in": {"$ne": None},
                    "status": {"$in": ["PRESENT", "WFH", "ON_DUTY"]},
                }
            },
            {
                "$lookup": {
                    "from": "employees",
                    "let": {"code": "$emp_code"},
                    "pipeline": [
                        {"$match": {"$expr": {"$eq": ["$emp_code", "$$code"]}}},
                        {"$project": {"department": 1, "_id": 0}},
                    ],
                    "as": "_employee",
                }
            },
            {"$unwind": "$_employee"},
            {
                "$group": {
                    "_id": {
                        "department": "$_employee.department",
                        "attendance_date": "$date",
                    },
                    "department_daily_punch_in_count": {"$sum": 1},
                }
            },
            {
                "$project": {
                    "_id": 0,
                    "department": "$_id.department",
                    "attendance_date": "$_id.attendance_date",
                    "department_daily_punch_in_count": 1,
                }
            },
            {"$sort": {"department": 1, "attendance_date": 1}},
        ]
        return list(self.database.attendance_logs.aggregate(pipeline))

    def attendance_records_with_employees(
        self,
        start_date: str,
        end_date: str,
        department: str | None,
        limit: int,
    ) -> list[dict[str, Any]]:
        employee_match: dict[str, Any] = {}
        if department is not None:
            employee_match["department"] = department
        pipeline = [
            {
                "$match": {
                    "date": {"$gte": start_date, "$lte": end_date},
                }
            },
            {
                "$lookup": {
                    "from": "employees",
                    "let": {"code": "$emp_code"},
                    "pipeline": [
                        {"$match": {"$expr": {"$eq": ["$emp_code", "$$code"]}}},
                        {
                            "$project": {
                                "_id": 0,
                                "department": 1,
                                "shift_start": 1,
                                "shift_end": 1,
                            }
                        },
                    ],
                    "as": "_employee",
                }
            },
            {"$unwind": "$_employee"},
        ]
        if employee_match:
            pipeline.append(
                {
                    "$match": {
                        "_employee.department": department,
                    }
                }
            )
        pipeline.extend(
            [
                {
                    "$set": {
                        "department": "$_employee.department",
                        "shift_start": "$_employee.shift_start",
                        "shift_end": "$_employee.shift_end",
                    }
                },
                {"$sort": {"date": -1, "emp_code": 1}},
                {"$limit": limit},
            ]
        )
        return list(self.database.attendance_logs.aggregate(pipeline))
