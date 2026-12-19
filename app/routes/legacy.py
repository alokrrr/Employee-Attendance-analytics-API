"""Legacy HROne HTTP routes retained for contract compatibility."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pymongo.errors import PyMongoError

from app.api.dependencies import get_current_user, get_db
from app.schemas.attendance import (
    EmployeeIn,
    PunchInIn,
    PunchOutIn,
    RegularizeIn,
)
from app.services.analytics_service import AnalyticsService
from app.services.attendance_service import AttendanceService
from app.services.employee_service import EmployeeService

router = APIRouter(tags=["Legacy"])


@router.get("/health")
def health(db=Depends(get_db)):
    try:
        db.command("ping")
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="MongoDB unavailable") from exc
    return {"status": "ok"}


@router.get("/api/v1/health")
def health_v1(db=Depends(get_db)):
    return health(db=db)


@router.get("/api/v1/health/ready")
def readiness_v1(db=Depends(get_db)):
    return health(db=db)


@router.post("/employees", status_code=201)
def create_employee(
    body: EmployeeIn,
    db=Depends(get_db),
    user: dict = Depends(get_current_user),
):
    return EmployeeService(db).create(body, user)


@router.get("/employees")
def list_employees(
    department: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db=Depends(get_db),
    user: dict = Depends(get_current_user),
):
    return EmployeeService(db).list(department, page, page_size, user)


@router.post("/attendance/punch-in", status_code=201)
def punch_in(
    body: PunchInIn,
    db=Depends(get_db),
    user: dict = Depends(get_current_user),
):
    return AttendanceService(db).punch_in(body, user)


@router.post("/attendance/punch-out", status_code=200)
def punch_out(
    body: PunchOutIn,
    db=Depends(get_db),
    user: dict = Depends(get_current_user),
):
    return AttendanceService(db).punch_out(body, user)


@router.get("/attendance")
def list_attendance(
    emp_code: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    status: Literal["PRESENT", "ABSENT", "LEAVE", "WFH", "ON_DUTY"] | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db=Depends(get_db),
    user: dict = Depends(get_current_user),
):
    return AttendanceService(db).list(
        emp_code,
        date_from,
        date_to,
        status,
        page,
        page_size,
        user,
    )


@router.patch("/attendance/{emp_code}/{date}")
def regularize_attendance(
    emp_code: str,
    attendance_date: date = Path(alias="date"),
    body: RegularizeIn = ...,
    db=Depends(get_db),
    user: dict = Depends(get_current_user),
):
    return AttendanceService(db).regularize(emp_code, attendance_date, body, user)


@router.get("/analytics/employees/{emp_code}/monthly")
def employee_monthly(
    emp_code: str,
    month: str = Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    db=Depends(get_db),
    user: dict = Depends(get_current_user),
):
    return AnalyticsService(db).employee_monthly(emp_code, month, user)


@router.get("/analytics/departments/summary")
def department_summary(
    month: str = Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    department: str | None = None,
    db=Depends(get_db),
    user: dict = Depends(get_current_user),
):
    return AnalyticsService(db).department_summary(month, department, user)


@router.get("/analytics/leaderboard/late")
def late_leaderboard(
    month: str = Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    limit: int = Query(default=10, ge=1, le=50),
    department: str | None = None,
    db=Depends(get_db),
    user: dict = Depends(get_current_user),
):
    return AnalyticsService(db).late_leaderboard(
        month,
        limit,
        department,
        user,
    )


@router.get("/analytics/departments/{department}/trend")
def department_trend(
    department: str,
    from_date: date = Query(..., alias="from"),
    to_date: date = Query(..., alias="to"),
    db=Depends(get_db),
    user: dict = Depends(get_current_user),
):
    return AnalyticsService(db).department_trend(
        department,
        from_date,
        to_date,
        user,
    )


@router.get("/admin/explain/{endpoint}")
def explain_endpoint(
    endpoint: Literal[
        "attendance_list",
        "employee_monthly",
        "department_summary",
        "late_leaderboard",
        "department_trend",
    ],
    emp_code: str | None = None,
    month: str | None = Query(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    department: str | None = None,
    limit: int = Query(default=10, ge=1, le=50),
    date_from: date | None = None,
    date_to: date | None = None,
    status: Literal["PRESENT", "ABSENT", "LEAVE", "WFH", "ON_DUTY"] | None = None,
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db=Depends(get_db),
    user: dict = Depends(get_current_user),
):
    return AnalyticsService(db).explain(
        endpoint,
        emp_code,
        month,
        department,
        limit,
        date_from,
        date_to,
        status,
        from_date,
        to_date,
        page,
        page_size,
        user,
    )
