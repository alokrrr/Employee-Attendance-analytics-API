"""Protected machine-learning forecast routes."""

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.dependencies import get_current_user, get_db, get_model_registry
from app.ml.registry.schemas import ModelRegistryStatus
from app.schemas.ml import AttendanceForecastResponse
from app.services.ml_service import AttendanceForecastService

router = APIRouter(prefix="/ml", tags=["Machine Learning"])


@router.get(
    "/attendance-forecast",
    response_model=AttendanceForecastResponse,
)
def attendance_forecast(
    department: str,
    horizon_days: int = Query(default=7, ge=1, le=14),
    db=Depends(get_db),
    user=Depends(get_current_user),
    registry=Depends(get_model_registry),
):
    return AttendanceForecastService(db, registry=registry).forecast(
        department,
        horizon_days,
        user,
    )


@router.get("/status", response_model=ModelRegistryStatus)
def ml_status(
    user=Depends(get_current_user),
    registry=Depends(get_model_registry),
):
    if user["role"] not in {"HR", "ADMIN"}:
        raise HTTPException(
            status_code=403,
            detail="model status requires HR or administrator role",
        )
    payload = registry.status()
    return ModelRegistryStatus(**payload)
