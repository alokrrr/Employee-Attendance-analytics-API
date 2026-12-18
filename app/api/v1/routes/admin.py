"""Protected database diagnostics."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.dependencies import get_current_user, get_db
from app.services.analytics_service import AnalyticsService

router = APIRouter(prefix="/admin", tags=["Administration"])


@router.get("/explain/{endpoint}")
def explain_v1(
    endpoint: str,
    emp_code: str | None = None,
    month: str | None = None,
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

    return AnalyticsService(db).explain(
        endpoint=endpoint,
        emp_code=emp_code,
        month=month,
        department=department,
        limit=limit,
        date_from=date_from,
        date_to=date_to,
        status=status,
        from_date=from_date,
        to_date=to_date,
        page=page,
        page_size=page_size,
        user=user,
    )
