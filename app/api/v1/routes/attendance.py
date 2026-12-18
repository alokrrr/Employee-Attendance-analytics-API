"""Protected version 1 attendance and employee routes."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, StrictInt

from app.api.dependencies import get_current_user, get_db
from app.repositories.employee_repository import EmployeeRepository
from app.schemas.attendance import EmployeeIn, PunchInIn, PunchOutIn, RegularizeIn
from app.services.attendance_service import AttendanceService
from app.services.employee_service import EmployeeService

router = APIRouter(tags=["Attendance"])


class V1PunchInRequest(BaseModel):
    emp_code: str | None = None
    punched_at: StrictInt | None = Field(
        default=None, ge=100000000000, le=4102444800000
    )
    status: Literal["PRESENT", "WFH", "ON_DUTY"] = "PRESENT"


class V1PunchOutRequest(BaseModel):
    emp_code: str | None = None
    punched_at: StrictInt | None = Field(
        default=None, ge=100000000000, le=4102444800000
    )


def _employee_for_user(db, user: dict, emp_code: str | None = None) -> dict:
    if user["role"] == "EMPLOYEE":
        if not user.get("emp_code"):
            raise HTTPException(
                status_code=403, detail="employee identity is not linked"
            )
        return EmployeeRepository(db).find_by_code(user["emp_code"])
    if emp_code:
        return EmployeeRepository(db).find_by_code(emp_code)
    raise HTTPException(status_code=422, detail="emp_code is required")


def _authorize_employee(db, user: dict, emp_code: str) -> dict:
    employee = EmployeeRepository(db).find_by_code(emp_code)
    if not employee:
        raise HTTPException(status_code=404, detail="employee not found")
    if user["role"] == "EMPLOYEE" and user.get("emp_code") != emp_code:
        raise HTTPException(status_code=403, detail="cannot access another employee")
    if user["role"] == "MANAGER" and employee["department"] not in user.get(
        "departments", []
    ):
        raise HTTPException(
            status_code=403, detail="department is outside manager authorization"
        )
    return employee


@router.post("/employees", status_code=201)
def create_employee_v1(
    body: EmployeeIn, db=Depends(get_db), user=Depends(get_current_user)
):
    return EmployeeService(db).create(body, user)


@router.get("/employees")
def list_employees_v1(
    department: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db=Depends(get_db),
    user=Depends(get_current_user),
):
    return EmployeeService(db).list(department, page, page_size, user)


@router.post("/attendance/punch-in", status_code=201)
def punch_in_v1(
    body: V1PunchInRequest, db=Depends(get_db), user=Depends(get_current_user)
):
    if (
        user["role"] == "EMPLOYEE"
        and body.emp_code
        and body.emp_code != user.get("emp_code")
    ):
        raise HTTPException(
            status_code=403, detail="cannot punch in for another employee"
        )
    emp_code = user["emp_code"] if user["role"] == "EMPLOYEE" else body.emp_code
    if not emp_code:
        raise HTTPException(status_code=422, detail="emp_code is required")
    _authorize_employee(db, user, emp_code)
    if user["role"] not in {"EMPLOYEE", "ADMIN", "HR", "MANAGER"}:
        raise HTTPException(status_code=403, detail="insufficient permissions")
    punch_body = PunchInIn(
        emp_code=emp_code, punched_at=body.punched_at, status=body.status
    )
    return AttendanceService(db).punch_in(punch_body, user)


@router.post("/attendance/punch-out", status_code=200)
def punch_out_v1(
    body: V1PunchOutRequest, db=Depends(get_db), user=Depends(get_current_user)
):
    if (
        user["role"] == "EMPLOYEE"
        and body.emp_code
        and body.emp_code != user.get("emp_code")
    ):
        raise HTTPException(
            status_code=403, detail="cannot punch out for another employee"
        )
    emp_code = user["emp_code"] if user["role"] == "EMPLOYEE" else body.emp_code
    if not emp_code:
        raise HTTPException(status_code=422, detail="emp_code is required")
    _authorize_employee(db, user, emp_code)
    punch_body = PunchOutIn(emp_code=emp_code, punched_at=body.punched_at)
    return AttendanceService(db).punch_out(punch_body, user)


@router.get("/attendance")
def list_attendance_v1(
    emp_code: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    status_filter: Literal["PRESENT", "ABSENT", "LEAVE", "WFH", "ON_DUTY"]
    | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db=Depends(get_db),
    user=Depends(get_current_user),
):
    if emp_code:
        _authorize_employee(db, user, emp_code)
    return AttendanceService(db).list(
        emp_code,
        date_from,
        date_to,
        status_filter,
        page,
        page_size,
        user,
    )


class V1RegularizeRequest(RegularizeIn):
    regularized_by: str | None = None


@router.patch("/attendance/{emp_code}/{attendance_date}")
def regularize_v1(
    emp_code: str,
    attendance_date: date,
    body: V1RegularizeRequest,
    db=Depends(get_db),
    user=Depends(get_current_user),
):
    if user["role"] not in {"ADMIN", "HR", "MANAGER"}:
        raise HTTPException(
            status_code=403, detail="only authorized staff can regularize attendance"
        )
    employee = _authorize_employee(db, user, emp_code)
    if not employee:
        raise HTTPException(status_code=404, detail="employee not found")
    body.regularized_by = user["username"]
    return AttendanceService(db).regularize(emp_code, attendance_date, body, user)
