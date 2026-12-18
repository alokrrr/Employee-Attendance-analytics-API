"""Protected database diagnostics."""

from fastapi import APIRouter, Depends, HTTPException

from app.api.dependencies import get_db, get_current_user

router = APIRouter(prefix="/admin", tags=["Administration"])


@router.get("/explain/{endpoint}")
def explain_v1(
    endpoint: str,
    emp_code: str | None = None,
    month: str | None = None,
    department: str | None = None,
    db=Depends(get_db),
    user=Depends(get_current_user),
):
    if user["role"] not in {"ADMIN", "HR"}:
        raise HTTPException(
            status_code=403,
            detail="database diagnostics require HR or administrator role",
        )
    allowed = {
        "attendance_list",
        "employee_monthly",
        "department_summary",
        "late_leaderboard",
        "department_trend",
    }
    if endpoint not in allowed:
        raise HTTPException(status_code=422, detail="unknown explain endpoint")

    from app.main import explain_endpoint

    return explain_endpoint(
        endpoint=endpoint,
        emp_code=emp_code,
        month=month,
        department=department,
        user=user,
    )
