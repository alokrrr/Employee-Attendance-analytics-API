"""Protected version 1 analytics routes."""

from datetime import date

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import get_current_user, get_db
from app.services.analytics_service import AnalyticsService

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/employees/{emp_code}/monthly")
def employee_monthly_v1(
    emp_code: str,
    month: str = Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    db=Depends(get_db),
    user=Depends(get_current_user),
):
    return AnalyticsService(db).employee_monthly(emp_code, month, user)


@router.get("/departments/summary")
def department_summary_v1(
    month: str = Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    department: str | None = None,
    db=Depends(get_db),
    user=Depends(get_current_user),
):
    return AnalyticsService(db).department_summary(month, department, user)


@router.get("/leaderboard/late")
def leaderboard_v1(
    month: str = Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    limit: int = Query(default=10, ge=1, le=50),
    department: str | None = None,
    db=Depends(get_db),
    user=Depends(get_current_user),
):
    return AnalyticsService(db).late_leaderboard(
        month,
        limit,
        department,
        user,
    )


@router.get("/departments/{department}/trend")
def department_trend_v1(
    department: str,
    from_date: date = Query(..., alias="from"),
    to_date: date = Query(..., alias="to"),
    db=Depends(get_db),
    user=Depends(get_current_user),
):
    return AnalyticsService(db).department_trend(
        department,
        from_date,
        to_date,
        user,
    )
