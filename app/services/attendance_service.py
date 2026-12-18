"""Attendance business operations."""

from datetime import date, datetime, timedelta

from fastapi import HTTPException
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.core.attendance import (
    PRESENCE_STATUSES,
    UTC,
    attendance_filter,
    compute_attendance_date,
    compute_late_minutes,
    compute_overtime,
    compute_work_hours,
    datetime_from_epoch_ms,
    normalize_datetime,
    serialize_attendance,
    truncate_datetime,
)
from app.repositories.attendance_repository import AttendanceRepository
from app.repositories.employee_repository import EmployeeRepository
from app.schemas.attendance import PunchInIn, PunchOutIn, RegularizeIn


class AttendanceService:
    def __init__(self, database: Database) -> None:
        self.employees = EmployeeRepository(database)
        self.attendance = AttendanceRepository(database)

    def punch_in(self, body: PunchInIn, user: dict) -> dict:
        employee = self.employees.find_by_code(body.emp_code)
        if not employee:
            raise HTTPException(404, "employee not found")
        if user["role"] == "EMPLOYEE" and body.emp_code != user.get("emp_code"):
            raise HTTPException(403, "cannot punch in for another employee")
        if user["role"] == "MANAGER" and employee["department"] not in user.get(
            "departments", []
        ):
            raise HTTPException(403, "department is outside manager authorization")
        if user["role"] not in {"EMPLOYEE", "MANAGER", "HR", "ADMIN"}:
            raise HTTPException(403, "insufficient permissions")

        punched_at = datetime_from_epoch_ms(body.punched_at) or truncate_datetime(
            datetime.now(UTC)
        )
        attendance_date = compute_attendance_date(
            punched_at, employee["shift_start"], employee["shift_end"]
        )
        document = {
            "emp_code": body.emp_code,
            "date": attendance_date,
            "status": body.status,
            "punch_in": punched_at,
            "punch_out": None,
            "work_hours": None,
            "late_minutes": compute_late_minutes(
                punched_at, employee["shift_start"], employee["shift_end"]
            ),
            "overtime_minutes": 0,
            "half_day": False,
            "history": [],
        }
        try:
            self.attendance.insert(document)
        except DuplicateKeyError as exc:
            raise HTTPException(409, "already punched in for this date") from exc
        return serialize_attendance(document)

    def punch_out(self, body: PunchOutIn, user: dict) -> dict:
        employee = self.employees.find_by_code(body.emp_code)
        if not employee:
            raise HTTPException(404, "employee not found")
        if user["role"] == "EMPLOYEE" and body.emp_code != user.get("emp_code"):
            raise HTTPException(403, "cannot punch out for another employee")
        if user["role"] == "MANAGER" and employee["department"] not in user.get(
            "departments", []
        ):
            raise HTTPException(403, "department is outside manager authorization")
        if user["role"] not in {"EMPLOYEE", "MANAGER", "HR", "ADMIN"}:
            raise HTTPException(403, "insufficient permissions")

        punched_at = datetime_from_epoch_ms(body.punched_at) or truncate_datetime(
            datetime.now(UTC)
        )
        record = self.attendance.find_most_recent_punch_in(body.emp_code, punched_at)
        if not record:
            record = self.attendance.find_latest_record(body.emp_code)
            if not record:
                raise HTTPException(404, "no punch-in found")
            punch_in_dt = truncate_datetime(record["punch_in"])
            punch_out_dt = truncate_datetime(punched_at)
            if punch_out_dt <= punch_in_dt:
                raise HTTPException(422, "punch_out must be after punch_in")
            raise HTTPException(404, "no punch-in found")
        if record.get("punch_out") is not None:
            raise HTTPException(409, "record already punched out")

        punch_in_dt = truncate_datetime(record["punch_in"])
        punch_out_dt = truncate_datetime(punched_at)
        if punch_out_dt <= punch_in_dt:
            raise HTTPException(422, "punch_out must be after punch_in")
        if punch_out_dt - punch_in_dt > timedelta(hours=24):
            raise HTTPException(422, "punch_out exceeds 24 hours from punch_in")

        updated = {
            "punch_out": punched_at,
            "work_hours": compute_work_hours(punch_in_dt, punch_out_dt),
        }
        updated["overtime_minutes"] = compute_overtime(
            punch_out_dt,
            employee["shift_start"],
            employee["shift_end"],
            record["date"],
        )
        updated["half_day"] = updated["work_hours"] < 4.50
        result = self.attendance.punch_out(record["_id"], record["punch_in"], updated)
        if result.matched_count == 0:
            raise HTTPException(409, "record changed concurrently")
        record.update(updated)
        return serialize_attendance(record)

    def list(
        self,
        emp_code: str | None,
        date_from: date | None,
        date_to: date | None,
        status: str | None,
        page: int,
        page_size: int,
        user: dict,
    ) -> dict:
        if date_from and date_to and date_from > date_to:
            raise HTTPException(422, "date_from cannot be after date_to")
        query = attendance_filter(emp_code, date_from, date_to, status)

        if user["role"] == "EMPLOYEE":
            if not user.get("emp_code"):
                raise HTTPException(403, "employee identity is not linked")
            if emp_code and emp_code != user["emp_code"]:
                raise HTTPException(403, "cannot access another employee")
            query["emp_code"] = user["emp_code"]
        elif user["role"] == "MANAGER":
            if emp_code:
                employee = self.employees.find_by_code(emp_code)
                if not employee or employee["department"] not in user.get(
                    "departments", []
                ):
                    raise HTTPException(
                        403,
                        "department is outside manager authorization",
                    )
            else:
                query["emp_code"] = {
                    "$in": self.employees.find_department_codes(
                        user.get("departments", [])
                    )
                }
        elif user["role"] not in {"HR", "ADMIN"}:
            raise HTTPException(403, "insufficient permissions")

        total = self.attendance.count(query)
        documents = self.attendance.list(query, page, page_size)
        return {
            "items": [serialize_attendance(document) for document in documents],
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    def regularize(
        self,
        emp_code: str,
        attendance_date: date,
        body: RegularizeIn,
        user: dict,
    ) -> dict:
        employee = self.employees.find_by_code(emp_code)
        if not employee:
            raise HTTPException(404, "employee not found")
        if user["role"] == "EMPLOYEE":
            raise HTTPException(403, "only authorized staff can regularize attendance")
        if user["role"] == "MANAGER" and employee["department"] not in user.get(
            "departments", []
        ):
            raise HTTPException(403, "department is outside manager authorization")
        if user["role"] not in {"MANAGER", "HR", "ADMIN"}:
            raise HTTPException(403, "insufficient permissions")

        body.regularized_by = user["username"]
        record_query_date = attendance_date.isoformat()
        state_fields = (
            "status",
            "punch_in",
            "punch_out",
            "work_hours",
            "late_minutes",
            "overtime_minutes",
            "half_day",
            "history",
        )
        logical_defaults = {
            "punch_in": None,
            "punch_out": None,
            "work_hours": None,
            "late_minutes": 0,
            "overtime_minutes": 0,
            "half_day": False,
            "history": [],
        }

        for attempt in range(3):
            record = self.attendance.find_by_employee_and_date(
                emp_code, record_query_date
            )
            if not record:
                raise HTTPException(404, "attendance record not found")

            final_status = (
                body.status if body.status is not None else record.get("status")
            )
            final_punch_in = (
                normalize_datetime(record.get("punch_in"))
                if body.punch_in is None
                else datetime_from_epoch_ms(body.punch_in)
            )
            final_punch_out = (
                normalize_datetime(record.get("punch_out"))
                if body.punch_out is None
                else datetime_from_epoch_ms(body.punch_out)
            )

            if final_status in {"ABSENT", "LEAVE"}:
                if body.punch_in is not None or body.punch_out is not None:
                    raise HTTPException(
                        422,
                        "ABSENT or LEAVE records cannot have punch times",
                    )
                final_punch_in = None
                final_punch_out = None
            elif final_status not in PRESENCE_STATUSES:
                raise HTTPException(422, "status must be a valid attendance status")
            elif final_punch_in is None:
                raise HTTPException(422, "presence status requires a punch_in value")

            if final_punch_in is not None:
                final_punch_in = truncate_datetime(final_punch_in)
                if (
                    compute_attendance_date(
                        final_punch_in,
                        employee["shift_start"],
                        employee["shift_end"],
                    )
                    != record_query_date
                ):
                    raise HTTPException(422, "punch_in does not match attendance date")
                if final_punch_out is not None:
                    final_punch_out = truncate_datetime(final_punch_out)
                    if final_punch_out <= final_punch_in:
                        raise HTTPException(422, "punch_out must be after punch_in")
                    if final_punch_out - final_punch_in > timedelta(hours=24):
                        raise HTTPException(
                            422, "punch_out exceeds 24 hours from punch_in"
                        )

            if final_status in {"ABSENT", "LEAVE"}:
                updated = {
                    "status": final_status,
                    "punch_in": None,
                    "punch_out": None,
                    "work_hours": None,
                    "late_minutes": 0,
                    "overtime_minutes": 0,
                    "half_day": False,
                }
            else:
                late_minutes = compute_late_minutes(
                    final_punch_in,
                    employee["shift_start"],
                    employee["shift_end"],
                )
                if final_punch_out is None:
                    work_hours = None
                    overtime_minutes = 0
                    half_day = False
                else:
                    work_hours = compute_work_hours(final_punch_in, final_punch_out)
                    overtime_minutes = compute_overtime(
                        final_punch_out,
                        employee["shift_start"],
                        employee["shift_end"],
                        record_query_date,
                    )
                    half_day = work_hours < 4.50
                updated = {
                    "status": final_status,
                    "punch_in": final_punch_in,
                    "punch_out": final_punch_out,
                    "work_hours": work_hours,
                    "late_minutes": late_minutes,
                    "overtime_minutes": overtime_minutes,
                    "half_day": half_day,
                }

            changes: dict[str, dict] = {}
            for field, new_value in updated.items():
                old_value = record.get(field, logical_defaults.get(field))
                if isinstance(old_value, datetime):
                    old_value = normalize_datetime(old_value)
                if old_value != new_value:
                    changes[field] = {"from": old_value, "to": new_value}
            if not changes:
                if attempt:
                    raise HTTPException(409, "record changed concurrently")
                raise HTTPException(422, "request changes nothing")

            history_entry = {
                "at": truncate_datetime(datetime.now(UTC)),
                "by": body.regularized_by,
                "reason": body.reason,
                "changes": changes,
            }
            observed = []
            for field in state_fields:
                if field in record:
                    observed.append({field: {"$eq": record[field], "$exists": True}})
                else:
                    observed.append({field: {"$exists": False}})

            result = self.attendance.regularize(
                record, observed, updated, history_entry
            )
            if result.matched_count:
                updated_record = self.attendance.find_by_id(record["_id"])
                return serialize_attendance(updated_record)
            if attempt == 2:
                raise HTTPException(409, "record changed concurrently")

        raise HTTPException(409, "record changed concurrently")
