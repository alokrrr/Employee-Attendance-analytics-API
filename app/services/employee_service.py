"""Employee registration and retrieval business operations."""

from datetime import UTC, datetime

from fastapi import HTTPException
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.core.attendance import serialize_employee
from app.repositories.employee_repository import EmployeeRepository
from app.schemas.attendance import EmployeeIn


class EmployeeService:
    def __init__(self, database: Database) -> None:
        self.employees = EmployeeRepository(database)

    def create(self, body: EmployeeIn, user: dict) -> dict:
        if user["role"] not in {"HR", "ADMIN"}:
            raise HTTPException(
                403,
                "only HR or administrators can manage employees",
            )
        if self.employees.exists(body.emp_code):
            raise HTTPException(409, "emp_code already exists")

        document = body.model_dump()
        document["created_at"] = datetime.now(UTC).replace(microsecond=0)
        try:
            self.employees.insert(document)
        except DuplicateKeyError as exc:
            raise HTTPException(409, "emp_code already exists") from exc
        return serialize_employee(document)

    def list(
        self,
        department: str | None,
        page: int,
        page_size: int,
        user: dict,
    ) -> dict:
        if user["role"] == "EMPLOYEE":
            if not user.get("emp_code"):
                raise HTTPException(403, "employee identity is not linked")
            if department:
                employee = self.employees.find_by_code(user["emp_code"])
                if not employee or department != employee["department"]:
                    raise HTTPException(403, "cannot access another employee")
            query = {"emp_code": user["emp_code"]}
        elif user["role"] == "MANAGER":
            if department and department not in user.get("departments", []):
                raise HTTPException(
                    403,
                    "department is outside manager authorization",
                )
            query = {"department": {"$in": user.get("departments", [])}}
        elif user["role"] not in {"HR", "ADMIN"}:
            raise HTTPException(403, "insufficient permissions")
        else:
            query = {}

        if department is not None:
            query["department"] = department
        total = self.employees.count(query)
        items = self.employees.list(query, page, page_size)
        return {
            "items": [serialize_employee(item) for item in items],
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    def update(self, emp_code: str, changes: dict, user: dict) -> dict:
        if user["role"] not in {"HR", "ADMIN"}:
            raise HTTPException(
                403,
                "only HR or administrators can manage employees",
            )
        employee = self.employees.find_by_code(emp_code)
        if not employee:
            raise HTTPException(404, "employee not found")
        self.employees.update(emp_code, changes)
        updated = self.employees.find_by_code(emp_code)
        return serialize_employee(updated)
