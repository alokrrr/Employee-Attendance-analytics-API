"""Protected version 1 analytics routes."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.dependencies import get_db, get_current_user
from app.main import (
    department_summary_pipeline,
    department_trend_pipeline,
    employee_monthly_pipeline,
    leaderboard_pipeline,
    month_bounds,
)

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/employees/{emp_code}/monthly")
def employee_monthly_v1(
    emp_code: str,
    month: str = Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    db=Depends(get_db),
    user=Depends(get_current_user),
):
    month_bounds(month)
    if user["role"] == "EMPLOYEE" and emp_code != user.get("emp_code"):
        raise HTTPException(status_code=403, detail="cannot access another employee")
    employee = db.employees.find_one({"emp_code": emp_code})
    if not employee:
        raise HTTPException(status_code=404, detail="employee not found")
    if user["role"] == "MANAGER" and employee["department"] not in user.get(
        "departments", []
    ):
        raise HTTPException(
            status_code=403, detail="department is outside manager authorization"
        )
    result = next(
        db.employees.aggregate(employee_monthly_pipeline(emp_code, month)), None
    )
    if result is None:
        raise HTTPException(status_code=404, detail="employee not found")
    return {**result, "month": month}


@router.get("/departments/summary")
def department_summary_v1(
    month: str = Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    department: str | None = None,
    db=Depends(get_db),
    user=Depends(get_current_user),
):
    month_bounds(month)
    if user["role"] == "EMPLOYEE":
        raise HTTPException(status_code=403, detail="insufficient permissions")
    if user["role"] == "MANAGER":
        if department and department not in user.get("departments", []):
            raise HTTPException(
                status_code=403, detail="department is outside manager authorization"
            )
        department = department if department else None
        if department is None:
            # The aggregate pipeline is narrowed to authorized departments below.
            pass
    items = list(db.employees.aggregate(department_summary_pipeline(month, department)))
    if user["role"] == "MANAGER":
        items = [
            item for item in items if item["department"] in user.get("departments", [])
        ]
    return {"month": month, "items": items}


@router.get("/leaderboard/late")
def leaderboard_v1(
    month: str = Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    limit: int = Query(default=10, ge=1, le=50),
    department: str | None = None,
    db=Depends(get_db),
    user=Depends(get_current_user),
):
    if user["role"] == "EMPLOYEE":
        raise HTTPException(status_code=403, detail="insufficient permissions")
    month_bounds(month)
    if user["role"] == "MANAGER":
        if department and department not in user.get("departments", []):
            raise HTTPException(
                status_code=403, detail="department is outside manager authorization"
            )
    pipeline = leaderboard_pipeline(month, department)
    pipeline.append({"$match": {"rank": {"$lte": limit}}})
    items = list(db.attendance_logs.aggregate(pipeline))
    if user["role"] == "MANAGER":
        employee_codes = {
            item["emp_code"]
            for item in db.employees.find(
                {"department": {"$in": user.get("departments", [])}},
                {"emp_code": 1},
            )
        }
        items = [item for item in items if item["emp_code"] in employee_codes]
    return {"month": month, "items": items}


@router.get("/departments/{department}/trend")
def department_trend_v1(
    department: str,
    from_date: date = Query(..., alias="from"),
    to_date: date = Query(..., alias="to"),
    db=Depends(get_db),
    user=Depends(get_current_user),
):
    if user["role"] == "EMPLOYEE":
        raise HTTPException(status_code=403, detail="insufficient permissions")
    if user["role"] == "MANAGER" and department not in user.get("departments", []):
        raise HTTPException(
            status_code=403, detail="department is outside manager authorization"
        )
    if to_date < from_date:
        raise HTTPException(status_code=422, detail="to must be on or after from")
    if (to_date - from_date).days + 1 > 92:
        raise HTTPException(status_code=422, detail="range exceeds 92 days")
    if db.employees.find_one({"department": department}, {"_id": 1}) is None:
        raise HTTPException(status_code=404, detail="department not found")
    pipeline = department_trend_pipeline(
        department, from_date.isoformat(), to_date.isoformat()
    )
    return {"department": department, "items": list(db.aggregate(pipeline))}
