"""Protected version 1 attendance and employee routes."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, StrictInt

from app.api.dependencies import get_db, get_current_user
from app.main import (
    EmployeeIn,
    PunchInIn,
    PunchOutIn,
    RegularizeIn,
    serialize_attendance,
    serialize_employee,
)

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
        return db.employees.find_one({"emp_code": user["emp_code"]})
    if emp_code:
        return db.employees.find_one({"emp_code": emp_code})
    raise HTTPException(status_code=422, detail="emp_code is required")


def _authorize_employee(db, user: dict, emp_code: str) -> dict:
    employee = db.employees.find_one({"emp_code": emp_code})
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
    if user["role"] not in {"ADMIN", "HR"}:
        raise HTTPException(
            status_code=403, detail="only HR or administrators can manage employees"
        )
    if db.employees.find_one({"emp_code": body.emp_code}):
        raise HTTPException(status_code=409, detail="emp_code already exists")
    doc = body.model_dump()
    doc["created_at"] = __import__("datetime").datetime.now(
        __import__("datetime").timezone.utc
    )
    db.employees.insert_one(doc)
    return serialize_employee(doc)


@router.get("/employees")
def list_employees_v1(
    department: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db=Depends(get_db),
    user=Depends(get_current_user),
):
    query = {}
    if user["role"] == "MANAGER":
        query["department"] = {"$in": user.get("departments", [])}
        if department and department not in user.get("departments", []):
            raise HTTPException(
                status_code=403, detail="department is outside manager authorization"
            )
    elif user["role"] == "EMPLOYEE":
        if not user.get("emp_code"):
            raise HTTPException(
                status_code=403, detail="employee identity is not linked"
            )
        query["emp_code"] = user["emp_code"]
    elif user["role"] not in {"ADMIN", "HR"}:
        raise HTTPException(status_code=403, detail="insufficient permissions")
    if department:
        query["department"] = department
    total = db.employees.count_documents(query)
    docs = (
        db.employees.find(query)
        .sort("emp_code", 1)
        .skip((page - 1) * page_size)
        .limit(page_size)
    )
    return {
        "items": [serialize_employee(item) for item in docs],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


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
    from app.main import punch_in

    return punch_in(punch_body, user=user)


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
    from app.main import punch_out

    return punch_out(punch_body, user=user)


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
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=422, detail="date_from cannot be after date_to")
    query = {}
    if emp_code:
        _authorize_employee(db, user, emp_code)
        query["emp_code"] = emp_code
    elif user["role"] == "EMPLOYEE":
        if not user.get("emp_code"):
            raise HTTPException(
                status_code=403, detail="employee identity is not linked"
            )
        query["emp_code"] = user["emp_code"]
    elif user["role"] == "MANAGER":
        authorized = list(
            db.employees.find(
                {"department": {"$in": user.get("departments", [])}}, {"emp_code": 1}
            )
        )
        query["emp_code"] = {"$in": [item["emp_code"] for item in authorized]}
    elif user["role"] not in {"ADMIN", "HR"}:
        raise HTTPException(status_code=403, detail="insufficient permissions")
    if date_from or date_to:
        date_filter = {}
        if date_from:
            date_filter["$gte"] = date_from.isoformat()
        if date_to:
            date_filter["$lte"] = date_to.isoformat()
        query["date"] = date_filter
    if status_filter:
        query["status"] = status_filter
    total = db.attendance_logs.count_documents(query)
    docs = (
        db.attendance_logs.find(query)
        .sort([("date", -1), ("emp_code", 1)])
        .skip((page - 1) * page_size)
        .limit(page_size)
    )
    return {
        "items": [serialize_attendance(item) for item in docs],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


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
    from app.main import regularize_attendance

    return regularize_attendance(
        emp_code, attendance_date=attendance_date, body=body, user=user
    )
