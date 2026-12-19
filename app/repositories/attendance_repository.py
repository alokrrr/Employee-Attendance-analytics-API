"""Attendance MongoDB operations."""

from __future__ import annotations

from typing import Any

from pymongo.database import Database


class AttendanceRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def find_by_employee_and_date(
        self,
        emp_code: str,
        attendance_date: str,
    ) -> dict[str, Any] | None:
        return self.database.attendance_logs.find_one(
            {"emp_code": emp_code, "date": attendance_date}
        )

    def find_most_recent_punch_in(
        self,
        emp_code: str,
        punched_at,
    ) -> dict[str, Any] | None:
        return self.database.attendance_logs.find_one(
            {"emp_code": emp_code, "punch_in": {"$lte": punched_at}},
            sort=[("punch_in", -1)],
        )

    def find_latest_record(self, emp_code: str) -> dict[str, Any] | None:
        return self.database.attendance_logs.find_one(
            {"emp_code": emp_code},
            sort=[("punch_in", -1)],
        )

    def insert(self, document: dict[str, Any]) -> Any:
        return self.database.attendance_logs.insert_one(document)

    def punch_out(
        self,
        record_id: Any,
        punch_in: Any,
        updated: dict[str, Any],
    ) -> Any:
        return self.database.attendance_logs.update_one(
            {"_id": record_id, "punch_in": punch_in, "punch_out": None},
            {"$set": updated},
        )

    def regularize(
        self,
        record: dict[str, Any],
        observed: list[dict[str, Any]],
        updated: dict[str, Any],
        history_entry: dict[str, Any],
    ) -> Any:
        return self.database.attendance_logs.update_one(
            {"_id": record["_id"], "$and": observed},
            {"$set": updated, "$push": {"history": history_entry}},
        )

    def find_by_id(self, record_id: Any) -> dict[str, Any] | None:
        return self.database.attendance_logs.find_one({"_id": record_id})

    def count(self, query: dict[str, Any]) -> int:
        return self.database.attendance_logs.count_documents(query)

    def list(
        self,
        query: dict[str, Any],
        page: int,
        page_size: int,
    ) -> list[dict[str, Any]]:
        return list(
            self.database.attendance_logs.find(query)
            .sort([("date", -1), ("emp_code", 1)])
            .skip((page - 1) * page_size)
            .limit(page_size)
        )

    def history(self, emp_code: str, attendance_date: str) -> list[dict[str, Any]]:
        record = self.find_by_employee_and_date(emp_code, attendance_date)
        return record.get("history", []) if record else []

    def find_by_date_range(
        self,
        start_date: str,
        end_date: str,
        limit: int,
        emp_code: str | None = None,
    ) -> list[dict[str, Any]]:
        query: dict[str, Any] = {
            "date": {"$gte": start_date, "$lte": end_date},
        }
        if emp_code is not None:
            query["emp_code"] = emp_code
        return list(
            self.database.attendance_logs.find(query)
            .sort([("date", -1), ("emp_code", 1)])
            .limit(limit)
        )
