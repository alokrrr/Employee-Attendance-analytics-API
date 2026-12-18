"""Employee MongoDB operations."""

from typing import Any

from pymongo.database import Database


class EmployeeRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def find_by_code(self, emp_code: str) -> dict[str, Any] | None:
        return self.database.employees.find_one({"emp_code": emp_code})

    def exists(self, emp_code: str) -> bool:
        return self.find_by_code(emp_code) is not None

    def insert(self, document: dict[str, Any]) -> Any:
        return self.database.employees.insert_one(document)

    def update(self, emp_code: str, changes: dict[str, Any]) -> Any:
        return self.database.employees.update_one(
            {"emp_code": emp_code},
            {"$set": changes},
        )

    def find_department_codes(
        self,
        departments: list[str],
    ) -> list[str]:
        return [
            item["emp_code"]
            for item in self.database.employees.find(
                {"department": {"$in": departments}},
                {"emp_code": 1, "_id": 0},
            )
        ]

    def find_department(self, department: str) -> dict[str, Any] | None:
        return self.database.employees.find_one(
            {"department": department},
            {"_id": 1},
        )

    def count(self, query: dict[str, Any]) -> int:
        return self.database.employees.count_documents(query)

    def list(
        self,
        query: dict[str, Any],
        page: int,
        page_size: int,
    ) -> list[dict[str, Any]]:
        return list(
            self.database.employees.find(query, {"_id": 0})
            .sort("emp_code", 1)
            .skip((page - 1) * page_size)
            .limit(page_size)
        )
