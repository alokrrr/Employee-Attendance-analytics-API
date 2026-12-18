"""Protected attendance anomaly detection routes."""

from datetime import date

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import get_current_user, get_db, get_model_registry
from app.services.anomaly_service import AttendanceAnomalyService

router = APIRouter(prefix="/ml", tags=["Machine Learning"])


@router.get("/attendance-anomalies")
def attendance_anomalies(
    department: str | None = None,
    start_date: date = Query(...),
    end_date: date = Query(...),
    anomaly_type: str | None = None,
    limit: int = Query(default=50, ge=1, le=500),
    db=Depends(get_db),
    user=Depends(get_current_user),
    registry=Depends(get_model_registry),
):
    return AttendanceAnomalyService(db, registry=registry).find_anomalies(
        department,
        start_date,
        end_date,
        anomaly_type,
        limit,
        user,
    )
