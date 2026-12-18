"""Attendance time, rounding, and serialization helpers."""

import re
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Optional

from fastapi import HTTPException

IST = timezone(timedelta(hours=5, minutes=30))
UTC = timezone.utc
PRESENCE_STATUSES = {"PRESENT", "WFH", "ON_DUTY"}
DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"
MONTH_PATTERN = r"^\d{4}-(0[1-9]|1[0-2])$"

def normalize_datetime(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def truncate_datetime(dt: datetime) -> datetime:
    normalized = normalize_datetime(dt)
    return normalized.replace(microsecond=0)


def datetime_from_epoch_ms(value: Optional[int]) -> Optional[datetime]:
    if value is None:
        return None
    return datetime.fromtimestamp(value // 1000, tz=UTC)


def to_epoch_ms(dt: Optional[datetime]) -> Optional[int]:
    if dt is None:
        return None
    dt = truncate_datetime(dt)
    return int(dt.astimezone(UTC).timestamp() * 1000)


def parse_time_hm(value: str) -> time:
    h, m = map(int, value.split(":"))
    return time(hour=h, minute=m)


def to_ist(dt: datetime) -> datetime:
    dt = truncate_datetime(dt)
    return dt.astimezone(IST)


def half_up(value: float, digits: int = 2) -> float:
    quant = Decimal("1").scaleb(-digits)
    return float(Decimal(str(value)).quantize(quant, rounding=ROUND_HALF_UP))


def compute_attendance_date(
    punch_in: datetime, shift_start: str, shift_end: str
) -> str:
    local = to_ist(punch_in)
    shift_start_time = parse_time_hm(shift_start)
    shift_end_time = parse_time_hm(shift_end)
    if shift_end_time <= shift_start_time:
        if local.time() < shift_end_time:
            candidate = local.date() - timedelta(days=1)
        else:
            candidate = local.date()
    else:
        candidate = local.date()
    return candidate.isoformat()


def shift_start_dt_for_record(
    punch_in: datetime, shift_start: str, shift_end: str
) -> datetime:
    record_date = date.fromisoformat(
        compute_attendance_date(punch_in, shift_start, shift_end)
    )
    h, m = map(int, shift_start.split(":"))
    return datetime.combine(record_date, time(hour=h, minute=m), tzinfo=IST)


def compute_late_minutes(punch_in: datetime, shift_start: str, shift_end: str) -> int:
    local = to_ist(punch_in)
    start_dt = shift_start_dt_for_record(local, shift_start, shift_end)
    elapsed_seconds = int((local - start_dt).total_seconds())
    return elapsed_seconds // 60 if elapsed_seconds > 600 else 0


def compute_work_hours(punch_in: datetime, punch_out: datetime) -> float:
    start = truncate_datetime(punch_in)
    end = truncate_datetime(punch_out)
    seconds = int((end - start).total_seconds())
    hours = Decimal(seconds) / Decimal(3600)
    return float(hours.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def shift_end_dt_for_record(
    attendance_date: str, shift_start: str, shift_end: str
) -> datetime:
    record_day = date.fromisoformat(attendance_date)
    end_day = (
        record_day + timedelta(days=1)
        if parse_time_hm(shift_end) <= parse_time_hm(shift_start)
        else record_day
    )
    end_time = parse_time_hm(shift_end)
    return datetime.combine(end_day, end_time, tzinfo=IST)


def compute_overtime(
    punch_out: datetime, shift_start: str, shift_end: str, attendance_date: str
) -> int:
    local = to_ist(punch_out)
    end_dt = shift_end_dt_for_record(attendance_date, shift_start, shift_end)
    elapsed_seconds = int((local - end_dt).total_seconds())
    overtime_minutes = elapsed_seconds // 60
    if overtime_minutes < 30:
        return 0
    return overtime_minutes


def serialize_employee(doc: dict[str, Any]) -> dict[str, Any]:
    out = dict(doc)
    if "created_at" in out and out["created_at"] is not None:
        out["created_at"] = to_epoch_ms(out["created_at"])
    out.pop("_id", None)
    return out


def serialize_attendance(doc: dict[str, Any]) -> dict[str, Any]:
    out = {
        "emp_code": doc.get("emp_code"),
        "date": doc.get("date"),
        "status": doc.get("status"),
        "punch_in": doc.get("punch_in"),
        "punch_out": doc.get("punch_out"),
        "work_hours": doc.get("work_hours"),
        "late_minutes": doc.get("late_minutes", 0),
        "overtime_minutes": doc.get("overtime_minutes", 0),
        "half_day": doc.get("half_day", False),
        "history": doc.get("history", []) or [],
    }
    for key in ("punch_in", "punch_out"):
        out[key] = to_epoch_ms(out[key])
    history = []
    for item in out["history"]:
        entry = dict(item)
        entry["at"] = to_epoch_ms(entry.get("at"))
        changes = {}
        for field, value in entry.get("changes", {}).items():
            changes[field] = {
                "from": to_epoch_ms(value["from"])
                if isinstance(value.get("from"), datetime)
                else value.get("from"),
                "to": to_epoch_ms(value["to"])
                if isinstance(value.get("to"), datetime)
                else value.get("to"),
            }
        entry["changes"] = changes
        history.append(entry)
    out["history"] = history
    return out


def month_bounds(month: str) -> tuple[date, date]:
    if not isinstance(month, str) or not re.fullmatch(MONTH_PATTERN, month):
        raise HTTPException(422, "month must be in YYYY-MM format")
    year, month_no = map(int, month.split("-"))
    try:
        first = date(year, month_no, 1)
        next_month = date(year + (month_no == 12), (month_no % 12) + 1, 1)
    except ValueError as exc:
        raise HTTPException(422, "invalid month") from exc
    return first, next_month - timedelta(days=1)


def attendance_filter(
    emp_code: Optional[str],
    date_from: Optional[date],
    date_to: Optional[date],
    status: Optional[str],
) -> dict[str, Any]:
    query: dict[str, Any] = {}
    if emp_code is not None:
        query["emp_code"] = emp_code
    if date_from is not None or date_to is not None:
        date_filter: dict[str, str] = {}
        if date_from is not None:
            date_filter["$gte"] = date_from.isoformat()
        if date_to is not None:
            date_filter["$lte"] = date_to.isoformat()
        query["date"] = date_filter
    if status is not None:
        query["status"] = status
    return query

