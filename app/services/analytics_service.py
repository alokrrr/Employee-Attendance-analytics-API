"""Analytics business orchestration."""

from datetime import date

from fastapi import HTTPException
from pymongo.database import Database

from app.core.attendance import attendance_filter, month_bounds
from app.pipelines.analytics import (
    department_summary_pipeline,
    department_trend_pipeline,
    employee_monthly_pipeline,
    leaderboard_pipeline,
)
from app.repositories.analytics_repository import AnalyticsRepository
from app.repositories.employee_repository import EmployeeRepository


class AnalyticsService:
    def __init__(self, database: Database) -> None:
        self.analytics = AnalyticsRepository(database)
        self.employees = EmployeeRepository(database)

    def employee_monthly(
        self,
        emp_code: str,
        month: str,
        user: dict,
    ) -> dict:
        month_bounds(month)
        employee = self.employees.find_by_code(emp_code)
        if not employee:
            raise HTTPException(404, "employee not found")
        if user["role"] == "EMPLOYEE" and emp_code != user.get("emp_code"):
            raise HTTPException(403, "cannot access another employee")
        if user["role"] == "MANAGER" and employee["department"] not in user.get(
            "departments", []
        ):
            raise HTTPException(
                403,
                "department is outside manager authorization",
            )
        if user["role"] not in {"EMPLOYEE", "MANAGER", "HR", "ADMIN"}:
            raise HTTPException(403, "insufficient permissions")

        result = self.analytics.employee_monthly(
            employee_monthly_pipeline(emp_code, month)
        )
        if result is None:
            raise HTTPException(404, "employee not found")
        return {**result, "month": month}

    def department_summary(
        self,
        month: str,
        department: str | None,
        user: dict,
    ) -> dict:
        month_bounds(month)
        if user["role"] == "EMPLOYEE":
            raise HTTPException(403, "insufficient permissions")
        if (
            user["role"] == "MANAGER"
            and department
            and department not in user.get("departments", [])
        ):
            raise HTTPException(
                403,
                "department is outside manager authorization",
            )
        elif user["role"] not in {"HR", "ADMIN", "MANAGER"}:
            raise HTTPException(403, "insufficient permissions")

        items = self.analytics.department_summary(
            department_summary_pipeline(month, department)
        )
        if user["role"] == "MANAGER":
            items = [
                item
                for item in items
                if item["department"] in user.get("departments", [])
            ]
        return {"month": month, "items": items}

    def late_leaderboard(
        self,
        month: str,
        limit: int,
        department: str | None,
        user: dict,
    ) -> dict:
        month_bounds(month)
        if user["role"] == "EMPLOYEE":
            raise HTTPException(403, "insufficient permissions")
        if (
            user["role"] == "MANAGER"
            and department
            and department not in user.get("departments", [])
        ):
            raise HTTPException(
                403,
                "department is outside manager authorization",
            )
        elif user["role"] not in {"HR", "ADMIN", "MANAGER"}:
            raise HTTPException(403, "insufficient permissions")

        pipeline = leaderboard_pipeline(month, department)
        pipeline.append({"$match": {"rank": {"$lte": limit}}})
        items = self.analytics.late_leaderboard(pipeline)
        if user["role"] == "MANAGER":
            employee_codes = set(
                self.employees.find_department_codes(user.get("departments", []))
            )
            items = [item for item in items if item["emp_code"] in employee_codes]
        return {"month": month, "items": items}

    def department_trend(
        self,
        department: str,
        from_date: date,
        to_date: date,
        user: dict,
    ) -> dict:
        if user["role"] == "EMPLOYEE":
            raise HTTPException(403, "insufficient permissions")
        if user["role"] == "MANAGER" and department not in user.get("departments", []):
            raise HTTPException(
                403,
                "department is outside manager authorization",
            )
        elif user["role"] not in {"MANAGER", "HR", "ADMIN"}:
            raise HTTPException(403, "insufficient permissions")
        if to_date < from_date:
            raise HTTPException(422, "to must be on or after from")
        if (to_date - from_date).days + 1 > 92:
            raise HTTPException(422, "range exceeds 92 days")
        if not self.employees.find_department(department):
            raise HTTPException(404, "department not found")

        pipeline = department_trend_pipeline(
            department,
            from_date.isoformat(),
            to_date.isoformat(),
        )
        items = self.analytics.department_trend(pipeline)
        return {"department": department, "items": items}

    def explain(
        self,
        endpoint: str,
        emp_code: str | None,
        month: str | None,
        department: str | None,
        limit: int,
        date_from: date | None,
        date_to: date | None,
        status: str | None,
        from_date: date | None,
        to_date: date | None,
        page: int,
        page_size: int,
        user: dict,
    ) -> dict:
        if user["role"] not in {"HR", "ADMIN"}:
            raise HTTPException(
                403,
                "database diagnostics require HR or administrator role",
            )
        if endpoint == "attendance_list":
            if date_from and date_to and date_from > date_to:
                raise HTTPException(422, "date_from cannot be after date_to")
            operation = {
                "find": "attendance_logs",
                "filter": attendance_filter(
                    emp_code,
                    date_from,
                    date_to,
                    status,
                ),
                "sort": {"date": -1, "emp_code": 1},
                "skip": (page - 1) * page_size,
                "limit": page_size,
            }
            collection = "attendance_logs"
        elif endpoint == "employee_monthly":
            if emp_code is None or month is None:
                raise HTTPException(422, "emp_code and month are required")
            month_bounds(month)
            operation = {
                "aggregate": "employees",
                "pipeline": employee_monthly_pipeline(emp_code, month),
                "cursor": {},
            }
            collection = "employees"
        elif endpoint == "department_summary":
            if month is None:
                raise HTTPException(422, "month is required")
            month_bounds(month)
            operation = {
                "aggregate": "employees",
                "pipeline": department_summary_pipeline(month, department),
                "cursor": {},
            }
            collection = "employees"
        elif endpoint == "late_leaderboard":
            if month is None:
                raise HTTPException(422, "month is required")
            month_bounds(month)
            pipeline = leaderboard_pipeline(month, department)
            pipeline.append({"$match": {"rank": {"$lte": limit}}})
            operation = {
                "aggregate": "attendance_logs",
                "pipeline": pipeline,
                "cursor": {},
            }
            collection = "attendance_logs"
        elif endpoint == "department_trend":
            if department is None or from_date is None or to_date is None:
                raise HTTPException(422, "from and to are required")
            if to_date < from_date or (to_date - from_date).days + 1 > 92:
                raise HTTPException(422, "invalid trend date range")
            operation = {
                "aggregate": 1,
                "pipeline": department_trend_pipeline(
                    department,
                    from_date.isoformat(),
                    to_date.isoformat(),
                ),
                "cursor": {},
            }
            collection = "database"
        else:
            raise HTTPException(422, "unknown explain endpoint")

        explain = self.analytics.explain(operation)
        return {
            "endpoint": endpoint,
            "collection": collection,
            "explain": explain,
        }
