"""Protected version 1 employee routes."""

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import get_current_user, get_db
from app.schemas.attendance import EmployeeIn
from app.services.employee_service import EmployeeService

router = APIRouter(prefix="/employees", tags=["Employees"])


@router.post("", status_code=201)
def create_employee(
    body: EmployeeIn,
    db=Depends(get_db),
    user=Depends(get_current_user),
):
    return EmployeeService(db).create(body, user)


@router.get("")
def list_employees(
    department: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db=Depends(get_db),
    user=Depends(get_current_user),
):
    return EmployeeService(db).list(
        department,
        page,
        page_size,
        user,
    )
