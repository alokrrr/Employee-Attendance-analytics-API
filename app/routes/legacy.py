"""Legacy HROne HTTP routes retained for contract compatibility."""

from datetime import date, datetime, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pymongo.errors import DuplicateKeyError

from app import main
from app.api.dependencies import get_current_user

router = APIRouter(tags=["Legacy"])


@router.get("/health")
def health():
    try:
        main.db.command("ping")
    except Exception as exc:
        raise HTTPException(status_code=503, detail="MongoDB unavailable") from exc
    return {"status": "ok"}


@router.get("/api/v1/health")
def health_v1():
    return health()


@router.get("/api/v1/health/ready")
def readiness_v1():
    return health()


@router.post("/employees", status_code=201)
def create_employee(body: main.EmployeeIn, user: dict = Depends(get_current_user)):
    if user["role"] not in {"HR", "ADMIN"}:
        raise HTTPException(403, "only HR or administrators can manage employees")
    if main.db.employees.find_one({"emp_code": body.emp_code}):
        raise HTTPException(409, "emp_code already exists")
    doc = body.model_dump()
    doc["created_at"] = main.truncate_datetime(datetime.now(main.UTC))
    try:
        main.db.employees.insert_one(doc)
    except DuplicateKeyError as exc:
        raise HTTPException(409, "emp_code already exists") from exc
    return main.serialize_employee(doc)


@router.get("/employees")
def list_employees(
    department: Optional[str] = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: dict = Depends(get_current_user),
):
    if user["role"] == "EMPLOYEE":
        if not user.get("emp_code"):
            raise HTTPException(403, "employee identity is not linked")
        if department:
            employee = main.db.employees.find_one({"emp_code": user["emp_code"]})
            if not employee or department != employee["department"]:
                raise HTTPException(403, "cannot access another employee")
        query = {"emp_code": user["emp_code"]}
    elif user["role"] == "MANAGER":
        if department and department not in user.get("departments", []):
            raise HTTPException(403, "department is outside manager authorization")
        query = {"department": {"$in": user.get("departments", [])}}
    elif user["role"] not in {"HR", "ADMIN"}:
        raise HTTPException(403, "insufficient permissions")
    else:
        query = {}
    if department is not None:
        query["department"] = department
    total = main.db.employees.count_documents(query)
    items = list(
        main.db.employees.find(query, {"_id": 0})
        .sort("emp_code", 1)
        .skip((page - 1) * page_size)
        .limit(page_size)
    )
    return {
        "items": [main.serialize_employee(item) for item in items],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("/attendance/punch-in", status_code=201)
def punch_in(body: main.PunchInIn, user: dict = Depends(get_current_user)):
    employee = main.db.employees.find_one({"emp_code": body.emp_code})
    if not employee:
        raise HTTPException(404, "employee not found")
    if user["role"] == "EMPLOYEE" and body.emp_code != user.get("emp_code"):
        raise HTTPException(403, "cannot punch in for another employee")
    if user["role"] == "MANAGER" and employee["department"] not in user.get("departments", []):
        raise HTTPException(403, "department is outside manager authorization")
    if user["role"] not in {"EMPLOYEE", "MANAGER", "HR", "ADMIN"}:
        raise HTTPException(403, "insufficient permissions")

    punched_at = main.datetime_from_epoch_ms(body.punched_at) or main.truncate_datetime(
        datetime.now(main.UTC)
    )
    attendance_date = main.compute_attendance_date(
        punched_at, employee["shift_start"], employee["shift_end"]
    )
    doc = {
        "emp_code": body.emp_code,
        "date": attendance_date,
        "status": body.status,
        "punch_in": punched_at,
        "punch_out": None,
        "work_hours": None,
        "late_minutes": main.compute_late_minutes(
            punched_at, employee["shift_start"], employee["shift_end"]
        ),
        "overtime_minutes": 0,
        "half_day": False,
        "history": [],
    }
    try:
        main.db.attendance_logs.insert_one(doc)
    except DuplicateKeyError as exc:
        raise HTTPException(409, "already punched in for this date") from exc
    return main.serialize_attendance(doc)


@router.post("/attendance/punch-out", status_code=200)
def punch_out(body: main.PunchOutIn, user: dict = Depends(get_current_user)):
    employee = main.db.employees.find_one({"emp_code": body.emp_code})
    if not employee:
        raise HTTPException(404, "employee not found")
    if user["role"] == "EMPLOYEE" and body.emp_code != user.get("emp_code"):
        raise HTTPException(403, "cannot punch out for another employee")
    if user["role"] == "MANAGER" and employee["department"] not in user.get("departments", []):
        raise HTTPException(403, "department is outside manager authorization")
    if user["role"] not in {"EMPLOYEE", "MANAGER", "HR", "ADMIN"}:
        raise HTTPException(403, "insufficient permissions")

    punched_at = main.datetime_from_epoch_ms(body.punched_at) or main.truncate_datetime(
        datetime.now(main.UTC)
    )
    record = main.db.attendance_logs.find_one(
        {"emp_code": body.emp_code, "punch_in": {"$lte": punched_at}},
        sort=[("punch_in", -1)],
    )
    if not record:
        raise HTTPException(404, "no punch-in found")
    if record.get("punch_out") is not None:
        raise HTTPException(409, "record already punched out")

    punch_in_dt = main.truncate_datetime(record["punch_in"])
    punch_out_dt = main.truncate_datetime(punched_at)
    if punch_out_dt <= punch_in_dt:
        raise HTTPException(422, "punch_out must be after punch_in")
    if punch_out_dt - punch_in_dt > timedelta(hours=24):
        raise HTTPException(422, "punch_out exceeds 24 hours from punch_in")

    updated = {
        "punch_out": punched_at,
        "work_hours": main.compute_work_hours(punch_in_dt, punch_out_dt),
        "overtime_minutes": main.compute_overtime(
            punch_out_dt,
            employee["shift_start"],
            employee["shift_end"],
            record["date"],
        ),
    }
    updated["half_day"] = updated["work_hours"] < 4.50
    result = main.db.attendance_logs.update_one(
        {"_id": record["_id"], "punch_in": record["punch_in"], "punch_out": None},
        {"$set": updated},
    )
    if result.matched_count == 0:
        raise HTTPException(409, "record changed concurrently")
    record.update(updated)
    return main.serialize_attendance(record)


@router.get("/attendance")
def list_attendance(
    emp_code: Optional[str] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    status: Optional[
        Literal["PRESENT", "ABSENT", "LEAVE", "WFH", "ON_DUTY"]
    ] = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: dict = Depends(get_current_user),
):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "date_from cannot be after date_to")
    query = main.attendance_filter(emp_code, date_from, date_to, status)
    if user["role"] == "EMPLOYEE":
        if not user.get("emp_code"):
            raise HTTPException(403, "employee identity is not linked")
        if emp_code and emp_code != user["emp_code"]:
            raise HTTPException(403, "cannot access another employee")
        query["emp_code"] = user["emp_code"]
    elif user["role"] == "MANAGER":
        if emp_code:
            employee = main.db.employees.find_one({"emp_code": emp_code})
            if not employee or employee["department"] not in user.get("departments", []):
                raise HTTPException(403, "department is outside manager authorization")
        else:
            departments = user.get("departments", [])
            emp_codes = [
                item["emp_code"]
                for item in main.db.employees.find(
                    {"department": {"$in": departments}}, {"emp_code": 1}
                )
            ]
            query["emp_code"] = {"$in": emp_codes}
    elif user["role"] not in {"HR", "ADMIN"}:
        raise HTTPException(403, "insufficient permissions")

    total = main.db.attendance_logs.count_documents(query)
    documents = list(
        main.db.attendance_logs.find(query)
        .sort([("date", -1), ("emp_code", 1)])
        .skip((page - 1) * page_size)
        .limit(page_size)
    )
    return {
        "items": [main.serialize_attendance(item) for item in documents],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.patch("/attendance/{emp_code}/{date}")
def regularize_attendance(
    emp_code: str,
    attendance_date: date = Path(alias="date"),
    body: main.RegularizeIn = ...,
    user: dict = Depends(get_current_user),
):
    employee = main.db.employees.find_one({"emp_code": emp_code})
    if not employee:
        raise HTTPException(404, "employee not found")
    if user["role"] == "EMPLOYEE":
        raise HTTPException(403, "only authorized staff can regularize attendance")
    if user["role"] == "MANAGER" and employee["department"] not in user.get("departments", []):
        raise HTTPException(403, "department is outside manager authorization")
    if user["role"] not in {"MANAGER", "HR", "ADMIN"}:
        raise HTTPException(403, "insufficient permissions")

    body.regularized_by = user["username"]
    record_query = {"emp_code": emp_code, "date": attendance_date.isoformat()}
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
        record = main.db.attendance_logs.find_one(record_query)
        if not record:
            raise HTTPException(404, "attendance record not found")

        final_status = body.status if body.status is not None else record.get("status")
        final_punch_in = (
            main.normalize_datetime(record.get("punch_in"))
            if body.punch_in is None
            else main.datetime_from_epoch_ms(body.punch_in)
        )
        final_punch_out = (
            main.normalize_datetime(record.get("punch_out"))
            if body.punch_out is None
            else main.datetime_from_epoch_ms(body.punch_out)
        )

        if final_status in {"ABSENT", "LEAVE"}:
            if body.punch_in is not None or body.punch_out is not None:
                raise HTTPException(
                    422, "ABSENT or LEAVE records cannot have punch times"
                )
            final_punch_in = None
            final_punch_out = None
        elif final_status not in main.PRESENCE_STATUSES:
            raise HTTPException(422, "status must be a valid attendance status")
        elif final_punch_in is None:
            raise HTTPException(422, "presence status requires a punch_in value")

        if final_punch_in is not None:
            final_punch_in = main.truncate_datetime(final_punch_in)
            if (
                main.compute_attendance_date(
                    final_punch_in,
                    employee["shift_start"],
                    employee["shift_end"],
                )
                != attendance_date.isoformat()
            ):
                raise HTTPException(422, "punch_in does not match attendance date")
            if final_punch_out is not None:
                final_punch_out = main.truncate_datetime(final_punch_out)
                if final_punch_out <= final_punch_in:
                    raise HTTPException(422, "punch_out must be after punch_in")
                if final_punch_out - final_punch_in > timedelta(hours=24):
                    raise HTTPException(422, "punch_out exceeds 24 hours from punch_in")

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
            late_minutes = main.compute_late_minutes(
                final_punch_in,
                employee["shift_start"],
                employee["shift_end"],
            )
            if final_punch_out is None:
                work_hours = None
                overtime_minutes = 0
                half_day = False
            else:
                work_hours = main.compute_work_hours(final_punch_in, final_punch_out)
                overtime_minutes = main.compute_overtime(
                    final_punch_out,
                    employee["shift_start"],
                    employee["shift_end"],
                    attendance_date.isoformat(),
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

        changes = {}
        for field, new_value in updated.items():
            old_value = record.get(field, logical_defaults.get(field))
            if isinstance(old_value, datetime):
                old_value = main.normalize_datetime(old_value)
            if old_value != new_value:
                changes[field] = {"from": old_value, "to": new_value}
        if not changes:
            if attempt:
                raise HTTPException(409, "record changed concurrently")
            raise HTTPException(422, "request changes nothing")

        entry = {
            "at": main.truncate_datetime(datetime.now(main.UTC)),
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

        result = main.db.attendance_logs.update_one(
            {"_id": record["_id"], "$and": observed},
            {"$set": updated, "$push": {"history": entry}},
        )
        if result.matched_count:
            updated_record = main.db.attendance_logs.find_one({"_id": record["_id"]})
            return main.serialize_attendance(updated_record)
        if attempt == 2:
            raise HTTPException(409, "record changed concurrently")

    raise HTTPException(409, "record changed concurrently")


@router.get("/analytics/employees/{emp_code}/monthly")
def employee_monthly(
    emp_code: str,
    month: str = Query(pattern=main.MONTH_PATTERN),
    user: dict = Depends(get_current_user),
):
    main.month_bounds(month)
    if user["role"] not in {"EMPLOYEE", "MANAGER", "HR", "ADMIN"}:
        raise HTTPException(403, "insufficient permissions")
    employee = main.db.employees.find_one({"emp_code": emp_code})
    if not employee:
        raise HTTPException(404, "employee not found")
    if user["role"] == "EMPLOYEE" and emp_code != user.get("emp_code"):
        raise HTTPException(403, "cannot access another employee")
    if user["role"] == "MANAGER" and employee["department"] not in user.get("departments", []):
        raise HTTPException(403, "department is outside manager authorization")
    result = next(
        main.db.employees.aggregate(main.employee_monthly_pipeline(emp_code, month)),
        None,
    )
    if result is None:
        raise HTTPException(404, "employee not found")
    return {**result, "month": month}


@router.get("/analytics/departments/summary")
def department_summary(
    month: str = Query(pattern=main.MONTH_PATTERN),
    department: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    main.month_bounds(month)
    if user["role"] == "EMPLOYEE":
        raise HTTPException(403, "insufficient permissions")
    if user["role"] == "MANAGER":
        if department and department not in user.get("departments", []):
            raise HTTPException(403, "department is outside manager authorization")
    elif user["role"] not in {"HR", "ADMIN"}:
        raise HTTPException(403, "insufficient permissions")
    items = list(
        main.db.employees.aggregate(
            main.department_summary_pipeline(month, department)
        )
    )
    if user["role"] == "MANAGER":
        items = [
            item
            for item in items
            if item["department"] in user.get("departments", [])
        ]
    return {"month": month, "items": items}


@router.get("/analytics/leaderboard/late")
def late_leaderboard(
    month: str = Query(pattern=main.MONTH_PATTERN),
    limit: int = Query(default=10, ge=1, le=50),
    department: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    main.month_bounds(month)
    if user["role"] == "EMPLOYEE":
        raise HTTPException(403, "insufficient permissions")
    if user["role"] == "MANAGER":
        if department and department not in user.get("departments", []):
            raise HTTPException(403, "department is outside manager authorization")
    elif user["role"] not in {"HR", "ADMIN"}:
        raise HTTPException(403, "insufficient permissions")
    pipeline = main.leaderboard_pipeline(month, department)
    pipeline.append({"$match": {"rank": {"$lte": limit}}})
    items = list(main.db.attendance_logs.aggregate(pipeline))
    if user["role"] == "MANAGER":
        employee_codes = {
            item["emp_code"]
            for item in main.db.employees.find(
                {"department": {"$in": user.get("departments", [])}},
                {"emp_code": 1},
            )
        }
        items = [item for item in items if item["emp_code"] in employee_codes]
    return {"month": month, "items": items}


@router.get("/analytics/departments/{department}/trend")
def department_trend(
    department: str,
    from_date: date = Query(..., alias="from"),
    to_date: date = Query(..., alias="to"),
    user: dict = Depends(get_current_user),
):
    if user["role"] == "EMPLOYEE":
        raise HTTPException(403, "insufficient permissions")
    if user["role"] == "MANAGER" and department not in user.get("departments", []):
        raise HTTPException(403, "department is outside manager authorization")
    elif user["role"] not in {"MANAGER", "HR", "ADMIN"}:
        raise HTTPException(403, "insufficient permissions")
    if to_date < from_date:
        raise HTTPException(422, "to must be on or after from")
    if (to_date - from_date).days + 1 > 92:
        raise HTTPException(422, "range exceeds 92 days")
    if main.db.employees.find_one({"department": department}, {"_id": 1}) is None:
        raise HTTPException(404, "department not found")
    pipeline = main.department_trend_pipeline(
        department, from_date.isoformat(), to_date.isoformat()
    )
    return {"department": department, "items": list(main.db.aggregate(pipeline))}


@router.get("/admin/explain/{endpoint}")
def explain_endpoint(
    endpoint: Literal[
        "attendance_list",
        "employee_monthly",
        "department_summary",
        "late_leaderboard",
        "department_trend",
    ],
    emp_code: Optional[str] = None,
    month: Optional[str] = Query(default=None, pattern=main.MONTH_PATTERN),
    department: Optional[str] = None,
    limit: int = Query(default=10, ge=1, le=50),
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    status: Optional[
        Literal["PRESENT", "ABSENT", "LEAVE", "WFH", "ON_DUTY"]
    ] = None,
    from_date: Optional[date] = Query(default=None, alias="from"),
    to_date: Optional[date] = Query(default=None, alias="to"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: dict = Depends(get_current_user),
):
    if user["role"] not in {"HR", "ADMIN"}:
        raise HTTPException(
            403, "database diagnostics require HR or administrator role"
        )
    if endpoint == "attendance_list":
        if date_from and date_to and date_from > date_to:
            raise HTTPException(422, "date_from cannot be after date_to")
        operation = {
            "find": "attendance_logs",
            "filter": main.attendance_filter(
                emp_code, date_from, date_to, status
            ),
            "sort": {"date": -1, "emp_code": 1},
            "skip": (page - 1) * page_size,
            "limit": page_size,
        }
        explain = main.db.command(
            {"explain": operation, "verbosity": "executionStats"}
        )
        return {
            "endpoint": endpoint,
            "collection": "attendance_logs",
            "explain": explain,
        }
    if endpoint == "employee_monthly":
        if emp_code is None or month is None:
            raise HTTPException(422, "emp_code and month are required")
        main.month_bounds(month)
        operation = {
            "aggregate": "employees",
            "pipeline": main.employee_monthly_pipeline(emp_code, month),
            "cursor": {},
        }
    elif endpoint == "department_summary":
        if month is None:
            raise HTTPException(422, "month is required")
        main.month_bounds(month)
        operation = {
            "aggregate": "employees",
            "pipeline": main.department_summary_pipeline(month, department),
            "cursor": {},
        }
    elif endpoint == "late_leaderboard":
        if month is None:
            raise HTTPException(422, "month is required")
        main.month_bounds(month)
        pipeline = main.leaderboard_pipeline(month, department)
        pipeline.append({"$match": {"rank": {"$lte": limit}}})
        operation = {
            "aggregate": "attendance_logs",
            "pipeline": pipeline,
            "cursor": {},
        }
    else:
        if department is None or from_date is None or to_date is None:
            raise HTTPException(422, "from and to are required")
        if to_date < from_date or (to_date - from_date).days + 1 > 92:
            raise HTTPException(422, "invalid trend date range")
        if main.db.employees.find_one({"department": department}, {"_id": 1}) is None:
            raise HTTPException(404, "department not found")
        operation = {
            "aggregate": 1,
            "pipeline": main.department_trend_pipeline(
                department,
                from_date.isoformat(),
                to_date.isoformat(),
            ),
            "cursor": {},
        }
    explain = main.db.command(
        {"explain": operation, "verbosity": "executionStats"}
    )
    collection = (
        "database"
        if endpoint == "department_trend"
        else "attendance_logs"
        if endpoint == "late_leaderboard"
        else "employees"
    )
    return {"endpoint": endpoint, "collection": collection, "explain": explain}
